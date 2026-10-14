import re, glob, os, sys, pandas as pd
from datetime import datetime, timedelta
out=sys.argv[1]
ev=[]
for f in sorted(glob.glob('/Users/sallyliu/MapleMarket/logs/crawl_*.log')):
    cur=None; day=None; last=None
    for line in open(f, errors='replace'):
        m=re.match(r'Started (\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)', line)
        if m:
            cur=datetime.fromisoformat(m.group(1)+' '+m.group(2)); ev.append((cur,'start',f,line.strip())); continue
        if cur is None: continue
        m=re.search(r'(?<![\d.])(\d\d):(\d\d):(\d\d)(?![\d])', line)
        if m and ('Room ' in line or 'opening shop' in line or 'opened' in line or '===' in line or ' - ' in line):
            t=cur.replace(hour=int(m.group(1)),minute=int(m.group(2)),second=int(m.group(3)))
            if t < cur - timedelta(hours=1): t += timedelta(days=1)
            cur=t
        s=line.strip()
        k=None
        if s.startswith('Room ') : k='room'
        elif 'BUY ORDER sent' in s: k='order'
        elif 'ALERT feed_stale' in s: k='stale'
        elif 'buy check: the pricing feed' in s: k='stale2'
        elif 'WOULD BUY' in s: k='would'
        elif 'opening shop at' in s: k='shop'
        elif s.startswith('Done:'): k='done'
        if k: ev.append((cur,k,os.path.basename(f),s[:200]))
e=pd.DataFrame(ev,columns=['t','k','f','s'])
e.to_pickle(f'{out}/mac_log_events.pkl')
print(e.k.value_counts())
print(e[e.k=='start'][['t','f']].to_string())
