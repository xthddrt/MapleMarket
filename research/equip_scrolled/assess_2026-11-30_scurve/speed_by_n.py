"""How long a store's listing at about fair waits for a buyer, by kind and N, against our own (owner, 2026-12-01: "why is
estiamted hours to sell for the market so low for scrolls 500+ for n and nx 300+ ... are we properly accounting for the
stores that have quotes at fair prices and not sold when we checked"; "show me all the categories and all the n value
groups"). The gap to the next sale of the item by ANY store (the item's flow) is not a listing's wait: this is.

    FW=<fair_web folder> MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python speed_by_n.py <repo> <cache dir> <equipment scratch> <lean state.db folder>

Scrolls, NX, Etc (speed_by_price.py's method, split by the item's N at that moment): every single-unit shop row priced
0.97-1.00 of fair, the first time its shop was read: already sold then, or still for sale (the unsold are counted).
With the first reading at a mean age m, a row selling at rate h is already sold with chance h m / (1 + h m): h = share /
((1 - share) m), middle hours = ln 2 / h. m per kind as there: rows at 0.94-0.99 of fair come out at the 1.6 h of
research/sell_price/README.md. Writes market_listing_hours.json (the mean hours by speed_fit.BUCK) for speed_fit.py.
Equipment (speed_equip.py's listings: one seller's copy, 3+ identical sales, 0.97-1.00 of its group's fair), by the
rule's own N (identical sales, each weighing half as much every 4 days): the share sold by the first reading, within
24 h and within 3 days. Most never sell, so there is no middle; beside it, the hours to its group's next identical
sale, which is what the replay uses.
shortcut: one m per kind for every N (no store ages in this data), so the level hangs on that calibration; how the
hours change with N does not.
"""
import json, math, os, sqlite3, sys
import numpy as np, pandas as pd
import flat_cost_all_kinds as FC
import tabs_basic as TB
import speed_fit as SF

repo = os.path.abspath(sys.argv[1]); FW = os.environ["FW"]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402

BAND, REF, HL = (0.97, 0.99), (0.94, 0.99), FC.HALF_D * 86400e3      # (0.97-0.99: where our own prices sit, 0.98 x fair rounded down)
DAYS = float(os.environ.get("SPEED_DAYS", "14"))                    # the market's rows and our lots of the last DAYS days of the data
END = json.load(open(os.path.join(FW, "items.json")))["meta"]["snapshot_ms"]; START = END - DAYS * 86400e3
FINE = {"stat scrolls": (0, 25, 50, 100, 150, 250, 500, 750, 1000, 1500, 2500, np.inf), "NX": (0, 25, 50, 100, 200, 300, 450, 600, 900, 1500, np.inf),
        "Etc": (0, 150, 500, 1000, 1500, np.inf), "equipment": (0, 1, 2, 3, 6, 12, 25, 50, np.inf)}
FIT = {"stat scrolls": SF.BUCK[0], "NX": SF.BUCK[1], "Etc": SF.BUCK[0]}
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
kind_of = lambda i: "Etc" if trade_items.is_etc(i) else ("stat scrolls" if i // 10000 not in (207, 233) and (stack.get(i) or 1) > 1 else "NX")
ROWS = {k: [[], []] for k in FIT}; REFC = {k: np.zeros(2) for k in FIT}      # kind -> the N of its rows [sold at first sight, still for sale]
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")): continue
    s = assemble(FW, str(iid)); line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    if len(s["sales"]) < BR.MIN_SALES or not line: continue
    ft, fv = (np.array(c, float) for c in zip(*line)); k = kind_of(iid)
    T = np.sort(np.array([r[0] for r in s["sales"] if r[3] and r[4]], float)); cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / HL))])
    n_at = lambda t: cum[np.searchsorted(T, t, "right")] * 2.0 ** (-(t - T[0]) / HL)
    f = np.array([(r[0], r[3]) for r in s["sales"] if r[2] == "f" and r[4] == 1 and r[5] == 1 and r[3]], float).reshape(-1, 2)
    u = np.array([(r[0], r[2]) for r in s["quotes"] if r[3] == 1 and r[4] == 1 and r[2]], float).reshape(-1, 2)
    for j, x in enumerate((f, u)):
        x = x[x[:, 0] >= START] if len(x) else x
        if not len(x): continue
        i = np.searchsorted(ft, x[:, 0], "right") - 1; r = np.where(i >= 0, x[:, 1] / fv[np.maximum(i, 0)], np.nan)
        m = (r >= BAND[0]) & (r < BAND[1]); ROWS[k][j].append(n_at(x[m, 0])); REFC[k][j] += ((r >= REF[0]) & (r < REF[1])).sum()
ROWS = {k: [np.concatenate(v[0]), np.concatenate(v[1])] for k, v in ROWS.items()}
AGE = {k: (REFC[k][0] / REFC[k].sum()) / ((1 - REFC[k][0] / REFC[k].sum()) * (math.log(2) / 1.6)) for k in FIT}


def counts(k, e):
    """[sold at first sight, still for sale] by N bucket."""
    return np.array([np.bincount(np.searchsorted(e[1:-1], x, "right"), minlength=len(e) - 1) for x in ROWS[k]], float)


OUT = {}
for k, ki in (("stat scrolls", 0), ("NX", 1), ("Etc", 2)):
    c = counts(k, FIT[k]); tot = c.sum(1)
    OUT[ki] = [(1 - sh) * AGE[k] / sh for sh in ((c[0, b] / c[:, b].sum()) if c[:, b].sum() >= 50 else tot[0] / tot.sum() for b in range(c.shape[1]))]
json.dump(OUT, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "market_listing_hours.json"), "w"))      # (a listing's MEAN hours to sell by kind and the fit's N buckets)

R = {ki: r[r[:, 5] >= START / 1000] for ki, r in SF.real_lots().items()}
pf = {}
for b in SF.SS.buys:
    if b.get("fair") and b["sold"] and b["t"] >= START / 1000: pf.setdefault(b["kind"], []).extend(each / 0.97 / b["fair"] for how, k, each, t in b["sold"] if how != "NPC")
from datetime import datetime
print(f"the data's last {DAYS:g} days: {datetime.fromtimestamp(START / 1000):%m-%d %H:%M} to {datetime.fromtimestamp(END / 1000):%m-%d %H:%M}; our sold lots: " + ", ".join(f"{len(r)} from {datetime.fromtimestamp(r[:, 5].min()):%m-%d %H:%M} to {datetime.fromtimestamp(r[:, 5].max()):%m-%d %H:%M}" for r in R.values() if len(r)))
print("our own sale price over the fair at the buy, middle: " + "; ".join(f"{k} {np.median(v):.3f} ({len(v)} sales)" for k, v in pf.items() if k in ("stackable", "NX piece", "equip piece")))
print(f"listings at {BAND[0]:.2f}-{BAND[1]:.2f} of fair (one unit, the first reading of their shop); ours: our sold lots, store-open hours; hours are middle values")
for lab, B in (("THE FIT'S N GROUPS", FIT), ("ALL N GROUPS", FINE)):
    print(f"\n===== {lab}\nkind, N | the market's listings | already sold at the first reading | a listing's hours to sell | OUR lots | our hours | ours / the market's")
    for k, ki in (("stat scrolls", 0), ("NX", 1), ("Etc", None)):
        e = B[k]; c = counts(k, e); print(f" {k}: the first reading at a mean age of {AGE[k]:.2f} h")
        for b in list(range(len(e) - 1)) + [None]:
            n = c.sum(1) if b is None else c[:, b]; x = None if ki is None else (R[ki] if b is None else R[ki][np.searchsorted(e[1:-1], R[ki][:, 2], "right") == b])
            if n.sum() < 100: continue
            sh = n[0] / n.sum(); mid = math.log(2) * (1 - sh) * AGE[k] / sh
            print(("   all          " if b is None else f"   N {e[b]:>4.0f}-{min(e[b + 1], 9999):<4.0f}  ") + f"| {int(n.sum()):>7,} | {sh:5.1%} | {mid:5.2f} | "
                  + ("  - |     - |    -" if x is None or not len(x) else f"{len(x):3d} | {np.median(x[:, 1]):5.2f} | " + (f"{np.median(x[:, 1]) / mid:4.2f}" if len(x) >= 5 else "(few)")))

# equipment: speed_equip.py's listings, by the rule's N
st = sqlite3.connect(f"file:{sys.argv[4]}/state.db?mode=ro", uri=True); H = 3600e3
lo, hi = st.execute("SELECT min(t), max(t) FROM e_copy").fetchone(); A, Bq = max(lo + 2 * 24 * H, hi - DAYS * 24 * H), hi - 3 * 24 * H      # (first read in the last DAYS days, three days left to sell)
c = pd.read_sql("SELECT item, cell, serial, seller, min(t) t0, price p0, fair f0 FROM e_copy WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3 GROUP BY item, serial, seller", st)
s = pd.read_sql("SELECT item, cell, serial, seller, t, price, fair FROM e_sale WHERE serial IS NOT NULL AND fair IS NOT NULL AND ns >= 3", st).sort_values("t").drop_duplicates(["item", "serial", "seller"])
allc = pd.read_sql("SELECT item, serial, seller, min(t) t0 FROM e_copy WHERE serial IS NOT NULL GROUP BY item, serial, seller", st)
m = s.merge(allc, on=["item", "serial", "seller"], how="left"); first = m[m.t0.isna() | (m.t0 >= m.t)]
first = first[(first.t >= A) & (first.t <= Bq)].assign(r=lambda x: x.price / 10 ** x.fair, tt=lambda x: x.t, h=0.0, seen=False)
c = c[(c.t0 >= A) & (c.t0 <= Bq)].merge(s[["item", "serial", "seller", "t", "price"]], on=["item", "serial", "seller"], how="left")
sold = c.t.notna() & (c.t > c.t0) & (c.price >= 0.97 * c.p0)
c = c.assign(r=c.p0 / 10 ** c.f0, tt=c.t0, h=np.where(sold, (c.t - c.t0) / H, np.inf), seen=True)
d = pd.concat([first[["item", "cell", "r", "tt", "h", "seen"]], c[["item", "cell", "r", "tt", "h", "seen"]]], ignore_index=True)
d = d[(d.r >= BAND[0]) & (d.r < BAND[1]) & d.cell.notna()].reset_index(drop=True)
sales = {k: np.sort(g.t.values.astype(float)) for k, g in pd.read_sql("SELECT item, cell, t FROM e_sale WHERE cell IS NOT NULL", st).groupby(["item", "cell"])}
N = np.zeros(len(d))
for k, idx in d.groupby(["item", "cell"]).indices.items():
    T = sales.get(k)
    if T is None: continue
    cum = np.concatenate([[0.0], np.cumsum(2.0 ** ((T - T[0]) / HL))]); t = d.tt.values[idx].astype(float)
    N[idx] = cum[np.searchsorted(T, t, "left")] * 2.0 ** (-(t - T[0]) / HL)      # (the sales before it; its own sale left out)
d["N"] = N
nxt = np.full(len(d), np.inf)
for k, idx in d.groupby(["item", "cell"]).indices.items():
    T = sales.get(k)
    if T is None: continue
    t = d.tt.values[idx].astype(float); q = np.searchsorted(T, t, "right"); ok = q < len(T); nxt[idx[ok]] = (T[q[ok]] - t[ok]) / H      # (the group's next sale after it)
d["nxt"] = nxt; e = FINE["equipment"]; E3 = R[3]
print(f"\n===== EQUIPMENT, by the rule's N: {len(d):,} listings at {BAND[0]:.2f}-{BAND[1]:.2f} of their group's fair (first reading at about 1.7 h)")
print("N | the market's listings | sold by the first reading | within 24 h | within 3 days | hours to the group's next identical sale: middle (and the share with one within 3 days) | OUR lots | our hours (middle)")
for b in list(range(len(e) - 1)) + [None]:
    g = d if b is None else d[(d.N >= e[b]) & (d.N < e[b + 1])]; o = E3 if b is None else E3[(E3[:, 2] >= e[b]) & (E3[:, 2] < e[b + 1])]
    if len(g) < 100: continue
    sh = [float(((~g.seen) | (g.h <= t)).mean()) for t in (0, 24, 72)]
    print(("   all        " if b is None else f"   N {e[b]:>2.0f}-{min(e[b + 1], 999):<3.0f}   ") + f"| {len(g):>7,} | {sh[0]:5.1%} | {sh[1]:5.1%} | {sh[2]:5.1%} | "
          + f"{np.median(g.nxt):5.1f} ({(g.nxt <= 72).mean():4.0%})" + " | " + (f"{len(o):3d} | {np.median(o[:, 1]):5.2f}" if len(o) else "  0 |     -"))
