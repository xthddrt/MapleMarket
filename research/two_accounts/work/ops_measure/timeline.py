import pandas as pd, numpy as np, re, sys
D=sys.argv[1]
def load(m):
    rows=[]
    for line in open(f'{D}/pclog_{m}.tsv',errors='replace'):
        p=line.rstrip('\n').split('\t',2)
        if len(p)<3: continue
        rows.append((int(p[0]),pd.Timestamp(p[1]),p[2]))
    df=pd.DataFrame(rows,columns=['id','t','s'])
    # dedupe identical text within 120 s
    df['prev_same']=df.groupby('s').t.diff().dt.total_seconds()
    df=df[~(df.prev_same<=120)].reset_index(drop=True)
    return df
out={}
for m in ('desk1','desk2'):
    df=load(m)
    mode='unknown'; seg=[]; last_t=None; cur_start=df.t.iloc[0]
    def setmode(t,new):
        global mode,cur_start
    events=[]
    for t,s in zip(df.t,df.s):
        new=None
        if re.match(r'Arguments: --script',s): new='test'
        elif re.match(r'Arguments: --mover',s): new='starting'
        elif s.startswith('=== swap trade live test'): new='swap'
        elif re.match(r'=== SWAP \d+:',s): new='swap'
        elif re.search(r'SWAP \d+ done|all given to|LIVE TEST: (gave|received)|SWAP \d+ FAILED|LIVE TEST FAILED|swap \d+ was closed',s): new='after_swap'
        elif s.startswith('=== opening the store') : new='store_open'
        elif re.match(r'Ch \d+ room \d+: \d+% chance of space',s): new='store_open'
        elif 'STORE WINDOW UP' in s: new='store_open'
        elif s.startswith('OPENED') or 'is the shop: store open' in s: new='shop'
        elif s.startswith('=== buy order trip'): new='trip'
        elif re.match(r'=== \d+/18: channel',s) or re.match(r'Room \d+: ',s) or s.startswith('=== the stock is with the other account'): new='scrape'
        elif 'money_account_stopped' in s or s.startswith('=== the store didn') or s.startswith('FINISHED') or 'stop file seen' in s: new='down'
        elif s.startswith('=== orders only'): new='test'
        events.append((t,new))
    ev=pd.DataFrame(events,columns=['t','new'])
    # walk
    segs=[]; mode='unknown'; start=ev.t.iloc[0]; prev=ev.t.iloc[0]
    for t,new in zip(ev.t,ev.new):
        gap=(t-prev).total_seconds()
        if gap>900 and mode not in ('shop','down'):
            segs.append((start,prev,mode)); segs.append((prev,t,'down(no log)')); start=t
            if mode=='after_swap': mode='down'
        if new and new!=mode:
            if new=='after_swap': new='after_swap'
            segs.append((start,t,mode)); start=t; mode=new
        prev=t
    segs.append((start,ev.t.iloc[-1],mode))
    sg=pd.DataFrame(segs,columns=['a','b','mode']); sg['h']=(sg.b-sg.a).dt.total_seconds()/3600
    sg['mode']=sg['mode'].replace({'starting':'scrape','after_swap':'store_open' if False else 'after_swap'})
    out[m]=sg
    sg.to_pickle(f'{D}/timeline_{m}.pkl')
    print('==',m, sg.a.min(), sg.b.max(), 'total h %.2f' % sg.h.sum())
    print(sg.groupby('mode').h.sum().round(2).sort_values(ascending=False).to_string())
    # print compressed segments
    sg2=sg[sg.h>0.02].copy(); sg2['a']=sg2.a.dt.strftime('%m-%d %H:%M'); sg2['b']=sg2.b.dt.strftime('%H:%M')
    print(sg2.to_string(index=False))
