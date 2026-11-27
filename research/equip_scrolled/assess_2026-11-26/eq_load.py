"""Equipment sales and listed copies with their class (good / bad), from central/lean/state.db and central/central.db."""
import json, pickle, sqlite3, sys
import numpy as np
sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled"); sys.path.insert(0, "/home/bob/MapleMarket")
import data as ED

st = sqlite3.connect("file:central/lean/state.db?mode=ro", uri=True)
db = sqlite3.connect("file:central/central.db?mode=ro", uri=True)
gi = {i: (n, s) for i, n, s in db.execute("SELECT item_id, name, upgrade_slots FROM game_items WHERE category='Equip' AND is_cash=0 AND upgrade_slots>0")}
fam = ED.families(db)
items = {i: (t, json.loads(typ) if typ else None) for i, t, typ in st.execute("SELECT item, itype, typ FROM e_item")}
touch = {}
def touched(t):
    if t not in touch:
        pre = ED.ARMOR_PREFIX.get(t, t.lower())
        touch[t] = {f["stat"] for name, f in fam.items() if name.startswith(pre + " ")}
    return touch[t]
cells = {(i, c): json.loads(k) for i, c, k in st.execute("SELECT item, cell, key FROM e_cell")}

def roll(item, c):
    """(slots left, slots, roll of a copy against the item's normal one: +1 every differing stat higher, -1 every one lower,
    0 the same, 2 mixed), over the stats no scroll of its type raises... and over all stats for a clean copy."""
    final, L = cells[(item, c)]
    final = dict(final); typ = items[item][1] or {}
    d = [final.get(s, 0) - typ.get(s, 0) for s in set(final) | set(typ)]
    up, dn = any(x > 0 for x in d), any(x < 0 for x in d)
    return L, gi[item][1], (2 if up and dn else 1 if up else -1 if dn else 0)

up_s = dict(db.execute("SELECT id, upgrades FROM sales WHERE stats_checked=1 AND upgrades IS NOT NULL"))
S = []
for sid, item, c, t, p, seller, serial, fair, ns, base, seg in st.execute(
        "SELECT sid, item, cell, t, price, seller, serial, fair, ns, base, seg FROM e_sale ORDER BY t, sid"):
    if item not in gi or items[item][1] is None: continue
    L, N, r = roll(item, c)
    S.append((sid, item, c, t, p, seller, serial, fair, ns, base, seg, L, N, r, up_s.get(sid)))
print(len(S), "sales")
C = []
ids = [r[0] for r in st.execute("SELECT cid FROM e_copy")]
up_c = {}
for a in range(0, len(ids), 50000):
    up_c.update(db.execute("SELECT id, upgrades FROM listings WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(ids[a:a+50000]),)))
for cid, item, c, t, p, seller, serial, fair, ns, base, seg in st.execute(
        "SELECT cid, item, cell, t, price, seller, serial, fair, ns, base, seg FROM e_copy ORDER BY t, cid"):
    if item not in gi or items[item][1] is None: continue
    L, N, r = roll(item, c)
    C.append((cid, item, c, t, p, seller, serial, fair, ns, base, seg, L, N, r, up_c.get(cid)))
print(len(C), "copies")
pickle.dump({"S": S, "C": C, "names": {i: v[0] for i, v in gi.items()}}, open(sys.argv[1], "wb"))
