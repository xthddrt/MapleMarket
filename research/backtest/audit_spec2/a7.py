import sqlite3, gzip, re, os
con = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
names = set(n.lower() for (n,) in con.execute("select distinct seller from scans where seller is not null union select distinct seller from sales where seller is not null") if n and len(n)>=4)
itok = set()
for (n,) in con.execute("select name from game_items"):
    if n: itok |= set(re.findall(r'[a-z0-9_]+', n.lower()))
for (n,) in con.execute("select distinct item_name from listings"):
    if n: itok |= set(re.findall(r'[a-z0-9_]+', n.lower()))
hdr = {'equip','timing','certain','true','julian','days','quote','than','auto'}
O='outputs'
for fn in sorted(os.listdir(O)):
    p=os.path.join(O,fn); txt=(gzip.open(p,'rt').read() if fn.endswith('.gz') else open(p).read()).lower()
    hit = {h for h in names & set(re.findall(r'[a-z0-9_]+', txt)) if not h.isdigit() and h not in itok and h not in hdr}
    print(fn, sorted(hit))
