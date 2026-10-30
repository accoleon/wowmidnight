import csv,sys,collections,datetime as dt,statistics as st
S=sys.argv[1]; XP=sys.argv[2]
nxt={}
for r in csv.DictReader(open(XP),delimiter='\t'): nxt[int(r['Level'])]=int(r['Total'])
cum={1:0}
for l in range(2,92): cum[l]=cum[l-1]+nxt.get(l-1,0)
def tot(l,x): return cum.get(l,0)+x
rows=list(csv.reader(open(S+'/rh.tsv'),delimiter='\t'))[1:]
def day(ts): return (dt.datetime.utcfromtimestamp(int(ts))-dt.timedelta(hours=7)).strftime('%m-%d')  # PDT
def band(l):
  l=int(l); return 'L1-9' if l<10 else 'L10' if l==10 else 'L11-29' if l<30 else 'L30-49' if l<50 else 'L50-69' if l<70 else 'L70+'
agg=collections.defaultdict(lambda:[0,0,0,0,0,set()])
perbot=collections.defaultdict(lambda:[0,0])
for r in rows:
  g,_,_,rk,m,t0,t1,ams,le,xe,lx,xx,se,ss,qa,qc,gf,go,de,er=r
  if er=='travel_reselect' and int(ams)==0: pass
  h=int(ams)/3.6e6; gain=max(0,tot(int(lx),int(xx))-tot(int(le),int(xe)))
  k=(day(t1),band(le)); a=agg[k]; a[0]+=h;a[1]+=gain;a[2]+=int(qc);a[3]+=int(de);a[4]+=int(lx)-int(le);a[5].add(g)
  perbot[(day(t1),g)][0]+=h
print("1-90 total XP:",cum[90], " 1-80:",cum[80]," 80-90:",cum[90]-cum[80])
print("max bot-h per (day,bot):",round(max(v[0] for v in perbot.values()),1))
print(f"{'day':6}{'band':8}{'bots':>5}{'bot_h':>8}{'XPk':>9}{'XPk/h':>7}{'q/h':>6}{'lv':>5}{'h/lv':>6}{'dth/h':>6}")
for k in sorted(agg):
  a=agg[k]
  if a[0]<5: continue
  print(f"{k[0]:6}{k[1]:8}{len(a[5]):5}{a[0]:8.0f}{a[1]/1e3:9.0f}{a[1]/1e3/a[0]:7.1f}{a[2]/a[0]:6.2f}{a[4]:5}{(a[0]/a[4] if a[4] else 0):6.1f}{a[3]/a[0]:6.1f}")
