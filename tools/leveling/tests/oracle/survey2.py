import csv,sys,collections,datetime as dt,statistics as st
S=sys.argv[1]; XP=sys.argv[2]
nxt={int(r['Level']):int(r['Total']) for r in csv.DictReader(open(XP),delimiter='\t')}
cum={1:0}
for l in range(2,92): cum[l]=cum[l-1]+nxt.get(l-1,0)
tot=lambda l,x: cum.get(l,0)+x
rows=list(csv.reader(open(S+'/rh.tsv'),delimiter='\t'))[1:]
day=lambda ts:(dt.datetime.fromtimestamp(int(ts),dt.UTC)-dt.timedelta(hours=7)).strftime('%m-%d')
# per bot-day
bd=collections.defaultdict(lambda:[0.0,0])
for r in rows:
  g=r[0];h=int(r[7])/3.6e6;gain=max(0,tot(int(r[10]),int(r[11]))-tot(int(r[8]),int(r[9])))
  b=bd[(day(r[6]),g)];b[0]+=h;b[1]+=gain
print("per-day: bot-h, share of bot-h in bot-days <1k XP/h, median & p90 bot XP/h (bot-days>=2h)")
for d in sorted({k[0] for k in bd}):
  v=[x for k,x in bd.items() if k[0]==d and x[0]>=2]
  if not v: continue
  H=sum(x[0] for x in v); dead=sum(x[0] for x in v if x[1]/x[0]<1000)
  r=sorted(x[1]/x[0] for x in v)
  print(f"{d} bots={len(v):3} bot_h={H:6.0f} dead%={100*dead/H:4.0f} med={st.median(r)/1e3:5.1f}k p90={r[int(.9*len(r))-1]/1e3:5.1f}k max={r[-1]/1e3:5.1f}k")
# hours per level from bot_level_history played_s deltas
lh=collections.defaultdict(dict)
for r in list(csv.reader(open(S+'/lh.tsv'),delimiter='\t'))[1:]: lh[r[0]][int(r[1])]=(int(r[2]),int(r[3]))
band=lambda l:'L11-29' if l<30 else 'L30-49' if l<50 else 'L50-69' if l<70 else 'L70+'
hb=collections.defaultdict(list)
for g,m in lh.items():
  for l,(p,t) in m.items():
    if l-1 in m and l>10:
      dh=(p-m[l-1][0])/3600
      if dh>0: hb[band(l-1)].append((dh,nxt[l-1]))
print("\nplayed h per level (consecutive level-ups recorded, 10-16..10-20)")
for b in sorted(hb):
  v=hb[b]; hs=sorted(x[0] for x in v)
  print(f"{b}: n={len(v)} median {st.median(hs):.1f} h/level, p25 {hs[len(hs)//4]:.1f}, XP/h (sum) {sum(x[1] for x in v)/sum(hs)/1e3:.1f}k")
