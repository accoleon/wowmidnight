import csv,sys,collections
S=sys.argv[1]; XP=sys.argv[2]; T0=int(sys.argv[3])
nxt={int(r['Level']):int(r['Total']) for r in csv.DictReader(open(XP),delimiter='\t')}
cum={1:0}
for l in range(2,92): cum[l]=cum[l-1]+nxt.get(l-1,0)
tot=lambda l,x: cum.get(l,0)+x
b=collections.defaultdict(lambda:dict(h=0,xp=0,ex=0,q=0,d=0,lv=0,rk=collections.Counter(),name=''))
for r in list(csv.reader(open(S+'/rh.tsv'),delimiter='\t'))[1:]:
  if int(r[6])<T0: continue
  x=b[r[0]]; h=int(r[7])/3.6e6; x['h']+=h; x['xp']+=max(0,tot(int(r[10]),int(r[11]))-tot(int(r[8]),int(r[9])))
  x['ex']+=int(r[12]); x['q']+=int(r[15]); x['d']+=int(r[18]); x['lv']=max(x['lv'],int(r[10])); x['rk'][r[3].split('\\')[-1]]+=h; x['name']=r[1]
C=collections.defaultdict(lambda:[0,0.0,0,[]])
for g,x in b.items():
  if x['h']<1: continue
  rate=x['xp']/x['h']; top=x['rk'].most_common(1)[0][0]
  if rate>=3000: c='productive (>=3k XP/h)'
  elif x['d']/x['h']>20: c='death loop (>20 deaths/h)'
  elif x['lv']<=10: c='L<=10 starter/park'
  elif x['ex']==0 or x['ex']/x['h']<5: c='no steps run (travel to guide map fails)'
  elif x['q']==0: c='step churn (steps run, 0 quests)'
  else: c='other low-yield'
  e=C[c]; e[0]+=1; e[1]+=x['h']; e[2]+=x['xp']; e[3].append(f"{x['name']}:L{x['lv']}")
H=sum(e[1] for e in C.values())
for c,e in sorted(C.items(),key=lambda kv:-kv[1][1]):
  print(f"{c:42} bots={e[0]:3} bot_h={e[1]:6.0f} ({100*e[1]/H:3.0f}%) XP/h={e[2]/e[1]/1e3:5.1f}k  e.g. {' '.join(e[3][:6])}")
