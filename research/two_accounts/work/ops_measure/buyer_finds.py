import pandas as pd, re, sys
D=sys.argv[1]
def load(m):
    rows=[]
    for line in open(f'{D}/pclog_{m}.tsv',errors='replace'):
        p=line.rstrip('\n').split('\t',2)
        if len(p)==3: rows.append((pd.Timestamp(p[1]),p[2]))
    df=pd.DataFrame(rows,columns=['t','s'])
    df['prev']=df.groupby('s').t.diff().dt.total_seconds()
    return df[~(df.prev<=120)]
for m,wins in (('desk2',[('2026-10-13T05:35Z','2026-10-13T05:58Z'),('2026-10-13T06:34Z','2026-10-13T07:36Z'),('2026-10-13T14:44Z','2026-10-13T16:21Z'),('2026-10-14T02:46Z','2026-10-14T03:47Z')]),
               ('desk1',[('2026-10-13T16:24Z','2026-10-13T19:01Z'),('2026-10-13T19:01Z','2026-10-13T23:22Z')])):
    df=load(m)
    tl=pd.read_pickle(f'{D}/timeline_{m}.pkl')
    for a,b in wins:
        a,b=pd.Timestamp(a),pd.Timestamp(b)
        x=df[(df.t>=a)&(df.t<b)]
        own=x[x.s.str.contains(r'BUY bought: .*\(fair ')]
        ordb=x[x.s.str.contains(r'BUY bought: .*\(order ')]
        skipped=x[x.s.str.contains(r'buy skipped: .*not enough mesos')]
        cant=x[x.s.str.contains(r"^  order \d+ .*can't afford")]
        rooms=x[x.s.str.match(r'Room \d+: ')]
        def cost(rows):
            tot=0
            for s in rows.s:
                mm=re.search(r': (\d+) x ([\d,]+) \(',s)
                if mm: tot+=int(mm.group(1))*int(mm.group(2).replace(',',''))
            return tot
        sc=tl[(tl.a<b)&(tl.b>a)&(tl['mode'].isin(['scrape','trip']))]
        h=((sc.b.clip(upper=b)-sc.a.clip(lower=a)).dt.total_seconds().sum())/3600
        print(f'{m} {a:%m-%d %H:%M}-{b:%H:%M}Z scrape+trip {h:.2f} h, rooms {len(rooms)} ({len(rooms)/max(h,1e-9):.0f}/h); own buys {len(own)} cost {cost(own):,} ; order buys {len(ordb)} cost {cost(ordb):,}; own finds skipped for mesos {len(skipped)} ({cost(skipped) if False else ""}); orders cant afford {len(cant)}')
        for s in own.s: print('     own:', s.strip()[:110])
        for s in skipped.s: print('     skipped:', s.strip()[:110])
