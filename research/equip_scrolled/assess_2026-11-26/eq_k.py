"""Our own equipment buys (the :8 buyer's buys.jsonl): each copy's stats from the shop's reading, subpar or not, and when it sold."""
import json, math, sqlite3, sys, statistics
from datetime import datetime
sys.path.insert(0, "/home/bob/MapleMarket"); sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-26")
import equip_feed as EF
import subpar as SP
M = SP.load()
db = sqlite3.connect("file:/home/bob/MapleMarket/central/central.db?mode=ro", uri=True)
st = sqlite3.connect("file:/home/bob/MapleMarket/central/lean/state.db?mode=ro", uri=True)
N_ = dict(db.execute("SELECT item_id, upgrade_slots FROM game_items WHERE category='Equip'"))
B = [json.loads(l) for l in open("/home/bob/MapleMarket-4/logs/buys.jsonl") if l.strip()]
S = [json.loads(l) for l in open("/home/bob/MapleMarket-4/logs/store_sales.jsonl") if l.strip()]
ts = lambda s: datetime.fromisoformat(s).timestamp()
for b in B:
    if b.get("outcome") != "bought" or b.get("kind") != "equip piece": continue
    r = db.execute("SELECT l.stats FROM listings l JOIN scans s ON s.id = l.scan_id WHERE s.seller = ? AND l.item_id = ? AND l.price = ? "
                   "AND s.scanned_at <= ? AND l.stats IS NOT NULL ORDER BY s.scanned_at DESC LIMIT 1",
                   (b["seller"], b["item_id"], int(b["price_each"] * b["bundle_size"]), b["at"])).fetchone()
    sold = next((s for s in S if s["name"] == b["name"] and s["at"] > b["at"]), None)
    S = [s for s in S if s is not sold]
    when = f'sold in {(ts(sold["at"]) - ts(b["at"])) / 3600:.1f} h at {sold["each"]:,}' if sold else "HELD"
    if r is None:
        print(f'{b["at"][5:16]} {b["name"]:26s} stats not found | {when}'); continue
    s = json.loads(r[0]); L = s["Remaining Enhancements"]["value"]; N = N_[b["item_id"]]
    final = {EF.TIP[k]: v["value"] for k, v in s.items() if k in EF.TIP and isinstance(v, dict) and isinstance(v.get("value"), (int, float))}
    item = b["item_id"]; t, typ = M["items"].get(item, (None, None))
    diff = {k: final.get(k, 0) - (typ or {}).get(k, 0) for k in set(final) | set(typ or {}) if final.get(k, 0) != (typ or {}).get(k, 0)}
    if L == N:
        bp = statistics.median([p for (p,) in st.execute("SELECT price FROM (SELECT price, t FROM e_sale WHERE item = ? AND seg = 0 ORDER BY t DESC LIMIT 50)", (item,))] or [0])
        verdict = f'clean, fair {b["fair"]:,.0f} vs clean normal {bp:,.0f}: ' + ("SUBPAR" if b["fair"] < bp else "good")
    else:
        E, want = SP.points(M, item, final, L, N)
        verdict = f'scrolled {N-L} of {N}, {E:.1f} 60%-scroll gains vs {want:.1f} expected: ' + ("SUBPAR" if E < want - 1e-9 else "good")
    print(f'{b["at"][5:16]} {b["name"]:26s} paid {b["cost"]:>9,} fair {b["fair"]:>11,.0f} | {verdict} | vs normal {diff} | {when}')
