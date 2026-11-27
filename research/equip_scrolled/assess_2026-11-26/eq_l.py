"""Every equipment buy of the :8 buyer so far: sold (store or NPC) or held, subpar or good (subpar.py), and the
identical copies other stores listed in the 3 days before now (for the held ones: what they compete with)."""
import json, sqlite3, sys, statistics, time
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket"); sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-26")
import equip_feed as EF
import subpar as SP
M = SP.load()
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
st = sqlite3.connect("file:/home/bob/MapleMarket/central/lean/state.db?mode=ro", uri=True)
N_ = dict(db.execute("SELECT item_id, upgrade_slots FROM game_items WHERE category='Equip'"))
L4 = "/home/bob/MapleMarket-4/logs/"
B = [json.loads(l) for l in open(L4 + "buys.jsonl") if l.strip()]
S = [json.loads(l) for l in open(L4 + "store_sales.jsonl") if l.strip()]
NPC = {i["name"] for l in open(L4 + "npc_sales.jsonl") if l.strip() for i in json.loads(l)["items"] if i["tab"] == "equip"}
O = {o["id"]: o for l in open(L4 + "orders.jsonl") if l.strip() for o in json.loads(l).get("claimed", [])}
ts = lambda s: datetime.fromisoformat(s).timestamp()
now = time.time()
def key(stats):
    s = json.loads(stats)
    return s["Remaining Enhancements"]["value"], {EF.TIP[k]: v["value"] for k, v in s.items() if k in EF.TIP and isinstance(v, dict) and isinstance(v.get("value"), (int, float))}
out = []
for b in B:
    if b.get("outcome") != "bought" or b.get("kind") not in ("equip piece", None): continue
    o = O.get(b.get("order_id"))   # the exact copy: the order's own scan, shop slot = listing position + 1
    r = o and db.execute("SELECT l.stats FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.seller = ? AND s.machine = ? AND s.scanned_at = ? "
                         "AND l.position = ? AND l.item_id = ? AND l.stats IS NOT NULL", (o["seller"], o["machine"], o["seen_at"][:19] + o["seen_at"][23:], o["slot"] - 1, b["item_id"])).fetchone()
    r = r or db.execute("SELECT l.stats FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.seller = ? AND l.item_id = ? AND l.price = ? "
                   "AND s.scanned_at <= ? AND l.stats IS NOT NULL ORDER BY s.scanned_at DESC LIMIT 1",
                   (b["seller"], b["item_id"], int(b["price_each"] * b["bundle_size"]), b["at"])).fetchone()
    sold = next((s for s in S if s["name"] == b["name"] and s["at"] > b["at"]), None)
    S = [s for s in S if s is not sold]
    row = dict(at=b["at"][5:16], name=b["name"], paid=b["cost"], fair=round(b["fair"]), item=b["item_id"])
    if sold: row.update(fate="sold", hours=(ts(sold["at"]) - ts(b["at"])) / 3600, got=sold["each"])
    elif b["name"] in NPC: row.update(fate="npc")
    else: row.update(fate="held", hours=(now - ts(b["at"])) / 3600)
    if r is None: row["verdict"] = "stats not found"; out.append(row); continue
    L, final = key(r[0]); N = N_[b["item_id"]]; item = b["item_id"]
    t, typ = M["items"].get(item, (None, None))
    row["diff"] = {k: final.get(k, 0) - (typ or {}).get(k, 0) for k in set(final) | set(typ or {}) if final.get(k, 0) != (typ or {}).get(k, 0)} if typ else final
    row["L"], row["N"], row["final"] = L, N, final
    if item not in M["items"]: row["verdict"] = "no normal copy known"
    elif L == N:
        bp = statistics.median([p for (p,) in st.execute("SELECT price FROM (SELECT price, t FROM e_sale WHERE item = ? AND seg = 0 ORDER BY t DESC LIMIT 50)", (item,))] or [0])
        row["verdict"] = ("SUBPAR" if b["fair"] < bp else "good") + f" (clean, fair vs clean normal {bp:,.0f})"
    else:
        E, want = SP.points(M, item, final, L, N)
        row["verdict"] = ("SUBPAR" if E < want - 1e-9 else "good") + f" (scrolled {N-L}/{N}: {E:.1f} gains vs {want:.1f})"
    # identical copies listed by others in the last 3 days (latest price per seller)
    since = datetime.fromtimestamp(now - 3 * 86400).astimezone().isoformat()
    asks = {}
    for sel, p, stt, at in db.execute("SELECT s.seller, l.price, l.stats, s.scanned_at FROM listings l JOIN scans s ON s.id = l.scan_id "
                                      "WHERE l.item_id = ? AND s.scanned_at >= ? AND l.stats IS NOT NULL ORDER BY s.scanned_at", (item, since)):
        if sel != "Brahma" and key(stt) == (L, final): asks[sel] = p
    row["asks"] = sorted(asks.values())
    out.append(row)
for r in out:
    h = f'{r.get("hours", 0):5.1f} h'
    print(f'{r["at"]} {r["name"][:24]:24s} paid {r["paid"]:>8,} fair {r["fair"]:>9,} {r["fate"]:4s} {h} got {r.get("got", ""):>9} | {r.get("verdict")} | {r.get("diff")} | identical asks 3 d: n={len(r.get("asks") or [])} p25={(r.get("asks") or [0])[len(r.get("asks") or [0]) // 4]:,}')
json.dump(out, open("/tmp/claude-1000/-home-bob-MapleMarket/1af15c91-8b4d-40d6-86b1-46166d5846f8/scratchpad/eq_l.json", "w"), default=str)
