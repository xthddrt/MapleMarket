import sqlite3, pandas as pd, gzip, re, os
con = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
names = set(n.lower() for (n,) in con.execute("select distinct seller from scans where seller is not null") if n and len(n) >= 4)
names |= set(n.lower() for (n,) in con.execute("select distinct seller from sales where seller is not null") if n and len(n) >= 4)
print('seller names', len(names))
O = 'outputs'
for fn in sorted(os.listdir(O)):
    p = os.path.join(O, fn)
    txt = (gzip.open(p,'rt').read() if fn.endswith('.gz') else open(p).read()).lower()
    toks = set(re.findall(r'[a-z0-9_]+', txt))
    hit = names & toks
    print(fn, 'header:', (txt.split('\n',1)[0][:300] if fn.endswith(('csv','gz')) else ''), '\n   seller-name token hits:', len(hit), sorted(hit)[:15])
