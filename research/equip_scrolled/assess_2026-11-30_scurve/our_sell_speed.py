"""How fast our own store sells what we buy, against what the 2%-under-fair rule expected (research/sell_price/README.md,
2026-11-25: a single unit at 0.95-0.99 of fair sells in 1.6 h, equipment in 9.5 h, middle), by kind, fair and, for
equipment, the number of identical sales (owner, 2026-12-01: "see if we are selling faster or slower than what we
expected to sell at given the price we list at vs fair").

    <repo>/.venv-research/bin/python our_sell_speed.py <cache dir with all_offers.pkl> <lean state.db folder> [<the buyer's logs folder>]

Ours: each bought lot (buys.jsonl) matched to its store sales (real_losers.py); hours from the buy to the lot's last
unit sold, on the clock and counting only the time the store stood (store_closed.jsonl). shortcut: the listing time is
not logged, so the hours start at the buy (a lot that waited for a slot counts its wait); upgrade when store.py logs it.
"""
import contextlib, io, json, os, pickle, runpy, sqlite3, sys
from datetime import datetime
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[:]
L = argv[3] if len(argv) > 3 else "/home/bob/MapleMarket-4/logs"
sys.argv = argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(HERE, "real_losers.py"))["buys"]
ts = lambda s: datetime.fromisoformat(s[:19]).timestamp()
ses = sorted((ts(r["opened_at"]), ts(r["closed_at"])) for r in map(json.loads, open(L + "/store_closed.jsonl")) if r.get("opened_at") and r.get("closed_at"))
SA, SB = np.array([a for a, b in ses]), np.array([b for a, b in ses])
stand = lambda a, z: float(np.clip(np.minimum(SB, z) - np.maximum(SA, a), 0, None).sum()) / 3600
LN = pickle.load(open(argv[1] + "/all_offers.pkl", "rb"))["lines"]
jd = lambda u: u / 86400 + 2440587.5
def fair_at(key, u):
    if key not in LN: return None
    T, V = LN[key]; i = np.searchsorted(T, jd(u), "right") - 1
    return float(V[i]) if i >= 0 else None
st = sqlite3.connect(f"file:{argv[2]}/state.db?mode=ro", uri=True)
def ident(b):
    """The identical sales the Equipment tab had for this copy when we bought it (e_copy.ns), or None."""
    # (the buy log's serial is the game's, the table's a hash of it: the copy is found by its item, seller and price)
    r = st.execute("SELECT ns FROM e_copy WHERE item = ? AND seller = ? AND abs(price - ?) < 1 AND t <= ? ORDER BY t DESC LIMIT 1",
                   (b["item_id"], b.get("seller"), b["price_each"], b["t"] * 1000 + 600e3)).fetchone()
    return r[0] if r else None

EXPECT = {"stackable": 1.6, "NX piece": 1.6, "equip piece": 9.5}      # the study's middle hours at 0.95-0.99 of fair
BYFAIR = {"stackable": (None, 1.2, 1.2, 1.3), "NX piece": (None, 1.6, 2.0, 2.9), "equip piece": (None, 4.3, 7.6, 9.7)}   # its classes: 40-100k, 100-300k, 300k+
rows = []
for b in buys:
    if b["kind"] not in EXPECT or not b.get("fair"): continue
    n = b["units"] - b["left"]; done = b["left"] == 0 and b["sold"] and not any(h == "NPC" for h, *_ in b["sold"])
    z = max(s[3] for s in b["sold"]) if b["sold"] else None
    gross = (b["got"] / n / 0.97) if n else None
    fs = fair_at(str(b["item_id"]), z) if z and b["kind"] != "equip piece" else None
    rows.append(dict(kind=b["kind"], fair=b["fair"], plan=b.get("sell_at") or b["fair"], done=bool(done), h=(z - b["t"]) / 3600 if done else None,
                     hs=stand(b["t"], z) if done else None, r_buy=gross / b["fair"] if done else None, r_sale=gross / fs if done and fs else None,
                     r_plan=gross / (b.get("sell_at") or b["fair"]) if done else None, ns=ident(b) if b["kind"] == "equip piece" else None, age=(buys[-1]["t"] - b["t"]) / 3600))
q = lambda v, p: float(np.quantile(v, p)) if len(v) else float("nan")
def line(lab, x, exp=None):
    d = [r for r in x if r["done"]]; h = np.array([r["h"] for r in d]); hs = np.array([r["hs"] for r in d]); un = [r for r in x if not r["done"]]
    if not len(d): return f"  {lab:24s} no lot sold out"
    rs = [r["r_sale"] for r in d if r["r_sale"]]
    return (f"  {lab:24s} {len(d):3d} sold | got / fair at the buy {q([r['r_buy'] for r in d], .5):.3f}" + (f", / fair at the sale {q(rs, .5):.3f}" if rs else "")
            + f" | hours on the clock: quarter {q(h, .25):.1f}, middle {q(h, .5):.1f}, three quarters {q(h, .75):.1f}, 90% {q(h, .9):.1f}; store standing: middle {q(hs, .5):.1f}"
            + f" | within 1 h {np.mean(h <= 1):.0%}, 6 h {np.mean(h <= 6):.0%}, 24 h {np.mean(h <= 24):.0%}"
            + (f" | expected middle {exp:.1f} h: ours x {q(h, .5) / exp:.2f} (standing x {q(hs, .5) / exp:.2f})" if exp else "")
            + (f" | not sold: {len(un)} (oldest {max(r['age'] for r in un) / 24:.1f} d)" if un else ""))
print(f"{len(rows)} lots bought with a fair, {buys[0]['at'][:10]} to {buys[-1]['at'][:10]}; the store stood {(SB - SA).sum() / 3600:.0f} h")
for k in EXPECT:
    x = [r for r in rows if r["kind"] == k]
    print(f"\n{k}"); print(line("all", x, EXPECT[k]))
    for i, (lo, hi) in enumerate(((0, 40e3), (40e3, 100e3), (100e3, 300e3), (300e3, 1e12))):
        print(line(f"fair {lo / 1e3:.0f}k-{min(hi, 9.99e9) / 1e3:.0f}k" if hi < 1e11 else "fair 300k+", [r for r in x if lo <= r["fair"] < hi], BYFAIR[k][i]))
    if k == "equip piece":
        d = [r for r in x if r["done"]]
        print(f"  got against the fair at the buy: 0.95 or more {np.mean([r['r_buy'] >= 0.95 for r in d]):.0%}; under 0.9 (priced down) {np.mean([r['r_buy'] < 0.9 for r in d]):.0%}; mean {np.mean([r['r_buy'] for r in d]):.3f}")
        for lab, f in (("N unknown", lambda n: n is None), ("N 3-5", lambda n: n is not None and n <= 5), ("N 6-15", lambda n: n is not None and 5 < n <= 15), ("N 16+", lambda n: n is not None and n > 15)):
            y = [r for r in x if f(r["ns"])]; dd = [r for r in y if r["done"]]
            print(line(lab, y) + (f" | got under 0.9 of fair: {np.mean([r['r_buy'] < 0.9 for r in dd]):.0%}" if dd else ""))
