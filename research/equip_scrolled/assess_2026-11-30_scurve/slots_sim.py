"""Two accounts, most profit, A and C free per kind: the store's slots and stock replayed with each item selling at a share
of its own daily volume (owner, 2026-12-01: "assume you don't care about losing buys but just maximum profit. and A and C
are both fully adjustable. for the 2 account situation. the only thing you have to analyze is the inventory and slots
management. so you want atleast 18 on the selling account ... as long as you don't have over 50 or something ... for peak
slots ... a stack of scrolls quantity sold should accurately represent market realities ... based on
average_daily_volume ... you can get rid of say 1/4 to 1/2 of average daily volume ... a simple parameterization").

    MM_SELL=0.99 <repo>/.venv-research/bin/python slots_sim.py <repo> <cache dir> <equipment scratch> <lean state.db folder> [<the buyer's logs>]

The selling rule (one number, PHI): while an item is in the store, our units of it sell at PHI x the item's daily volume
(units a day the market sold lately: its sales, each weighing half as much every 4 days; equipment: its identical sales
the same way), whatever the size of our stack. PHI is measured on our own real sales and run at 0.25 and 0.5.
The store: 18 slots, one per item (every unit of a scroll or Etc item in one slot; one copy of an NX item or one equipment
copy at a time), the items that bring the most a day first. The bag: a slot per stackable item, a slot per piece.
Two accounts: one buys, one stands as the store, each sells what it bought; they change over when the buyer's bag would
fill 4+ more of the 18 slots than the seller's (5 minutes without a store).
The search: per kind A in AS and C in CS, one kind at a time holding the others, twice round, for the most profit SOLD
(units sold within 3 days of the window's end at 0.97 x the store's price of min(fair, the next 24 h of sales' middle),
less what they cost) with no account over PEAK slots.
"""
import contextlib, io, os, pickle, runpy, sqlite3, sys
from collections import deque
import numpy as np
import flat_cost_all_kinds as FC, fit_ab as FA

repo = os.path.abspath(sys.argv[1]); cache, eqdir, leandir = sys.argv[2], sys.argv[3], sys.argv[4]
L = sys.argv[5] if len(sys.argv) > 5 else "/home/bob/MapleMarket-4/logs"
SLOTS, PEAK, SWAP_MIN, DT, TAU = 18, 50, 5.0, 10.0, FC.HALF_D / np.log(2)
AS = (0, 2, 5, 10, 20, 40, 80); CS = (0, 250, 500, 1000, 2000, 4000)
MULT = {}     # each kind's share of its volume against the scrolls' (measured on our own sales, below)
D = pickle.load(open(cache + "/all_offers.pkl", "rb")); d = D["d"]
o, _ = FC.prepare(d, D["t_end"], 4.0, repo, D.get("first"), D.get("first_ms")); o = o[o.price <= FC.CAP * o.Ft]
SALES = {k: (g.t.values, g.units.values) for k, g in d[d.src == "sale"].sort_values("t").groupby("key")}


def volume(key, t):
    """Units a day the market sold of an item up to t, each sale weighing half as much every 4 days."""
    if key not in SALES: return np.zeros(len(t))
    T, U = SALES[key]; cum = np.concatenate([[0.0], np.cumsum(U * 2.0 ** ((T - T[0]) / FC.HALF_D))])
    return cum[np.searchsorted(T, t, "right")] * 2.0 ** (-(np.asarray(t) - T[0]) / FC.HALF_D) / TAU


o = o.reset_index(drop=True); V = np.zeros(len(o))
for key, idx in o.groupby("key").indices.items(): V[idx] = volume(key, o.t.values[idx])
o["V"] = V
K = {k: g.reset_index(drop=True) for k, g in o.groupby("kind")}
e = FA.equipment(eqdir, repo); e["V"] = e.N / TAU
R = __import__("pandas").read_pickle(os.path.join(eqdir, os.environ.get("EQ_ROWS", "rows_zero.pkl")))
end = sqlite3.connect(f"file:{eqdir}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
R = FA.judged(R, end).sort_values("t", kind="stable").reset_index(drop=True)
e["gain"] = np.where(e.gain.isna(), (0.0 * e.price.values if os.environ.get("UNSOLD_LOSS", "1") == "0" else -e.price.values if os.environ.get("EQ_ROWS") else 0.97 * FC.list_price(R.sell.values) - e.price.values), e.gain.values)   # (a copy never seen resold: at our list price in the first runs; with EQ_ROWS, 2026-12-01, what it cost is lost)
K["equipment"] = e
KINDS = ["stackable (stat scrolls)", "non-stackable (NX, stars, bullets)", "Etc (the owner's seven)", "equipment"]
STK = {KINDS[0]: True, KINDS[1]: False, KINDS[2]: True, KINDS[3]: False}
W0, W1 = max(g.t.min() for g in K.values()), min(g.t.max() for g in K.values())
W1 -= float(os.environ.get("WIN_BACK", "0"))      # the window ended this many days earlier (a fit on days the later ones can check)
if os.environ.get("WIN_DAYS"): W0 = W1 - float(os.environ["WIN_DAYS"])     # the last WIN_DAYS days every kind can be judged on (a kind whose data starts later joins when it starts)
if os.environ.get("WIN_ALL") == "1": W0 = min(g.t.min() for g in K.values())      # every day of the data (owner, 2026-12-01: "literarly all the data we have"); a kind joins when its data starts
DAYS = W1 - W0


CACHE = {}


def lots_of(kind, a, c, live=False):
    if (kind, a, c, live) in CACHE: return CACHE[kind, a, c, live]
    g = K[kind]
    if live:
        idx = np.flatnonzero(((g.live > 0) & (g.price <= g.live)).values)
        if "cid" in g and len(idx): idx = idx[np.unique(g.cid.values[idx], return_index=True)[1]]
    else:
        idx = FA.take(g, FA.margin(g, a), c)
    idx = idx[(g.t.values[idx] >= W0) & (g.t.values[idx] <= W1)]
    key = g.key.values if kind != "equipment" else np.array([f"e{i}" for i in range(len(g))], object)
    out = [((g.t.values[i] - W0) * 1440, f"{kind[:2]}{key[i]}", float(g.units.values[i]), float(g.gain.values[i] / g.units.values[i]), float(g.price.values[i]), float(g.V.values[i]) * MULT[kind], STK[kind]) for i in idx]
    CACHE[kind, a, c, live] = out
    return out


def replay(lots, phi):
    lots = sorted(lots, key=lambda x: x[0]); end = int(DAYS * 1440 + 3 * 1440); st = [{}, {}]; listed = set(); s = 0; down = 0.0; i = 0
    prof = 0.0; units_sold = 0.0; n = 0; full = 0; used = 0.0; inv = [0.0, 0.0]; peak = [0, 0]; t = 0.0
    slots = lambda a: sum(1 if it[2] else int(np.ceil(it[3] - 1e-9)) for it in st[a].values())
    rate = lambda it: it[1] * it[0][0][1]
    while t < end:
        while i < len(lots) and lots[i][0] <= t:
            _, key, u, ug, pc, v, stk = lots[i]; it = st[1 - s].setdefault(key, [deque(), v, stk, 0.0]); it[0].append([u, ug, pc]); it[1] = v; it[3] += u; i += 1
        if down > 0: down -= DT
        else:
            for key in list(listed):
                it = st[s][key]; sell = phi * it[1] * DT / 1440
                while sell > 1e-12 and it[0]:
                    lot = it[0][0]; x = min(sell, lot[0]); prof += x * lot[1]; units_sold += x; lot[0] -= x; it[3] -= x; sell -= x
                    if lot[0] <= 1e-9: it[0].popleft()
                if not it[0]: del st[s][key]; listed.discard(key)
            if min(SLOTS, len(st[1 - s])) - min(SLOTS, len(st[s])) >= 4:
                s = 1 - s; listed = set(); down = SWAP_MIN
            if len(listed) < SLOTS and len(st[s]) > len(listed):
                for key in sorted((k for k in st[s] if k not in listed), key=lambda k: -rate(st[s][k]))[:SLOTS - len(listed)]: listed.add(key)
        if 1440 <= t < DAYS * 1440:
            n += 1; full += len(st[s]) >= SLOTS; used += len(listed); a_, b_ = slots(s), slots(1 - s); inv[s] += a_; inv[1 - s] += b_; peak[s] = max(peak[s], a_); peak[1 - s] = max(peak[1 - s], b_)
        t += DT
    left_u = sum(it[3] for a in st for it in a.values()); left_c = sum(l[0] * l[2] for a in st for it in a.values() for l in it[0])
    return dict(prof=prof, sold=units_sold, full=full / max(n, 1), used=used / max(n, 1), inv=(inv[0] / max(n, 1), inv[1] / max(n, 1)), peak=max(peak), left_u=left_u, left_c=left_c)


def run(params, phi, live=False):
    lots = [x for k in KINDS for x in lots_of(k, *params[k], live=live)]
    r = replay(lots, phi); r["buys"] = len(lots); r["paid"] = sum(x[2] * x[4] for x in lots); r["paper"] = sum(x[2] * x[3] for x in lots)
    return r


def show(lab, r):
    print(f"  {lab:46s} {r['buys']:5d} buys ({r['buys'] / DAYS:4.0f} a day), paid {r['paid'] / 1e6:6.2f}M | if all sold {FC.M(r['paper'])} | SOLD {FC.M(r['prof'])} ({r['prof'] / DAYS / 1e6:.2f}M a day), {r['sold']:,.0f} units"
          f" | left {r['left_u']:,.0f} units, {r['left_c'] / 1e6:.2f}M | seller has 18+ items {r['full']:.0%} of the time, {r['used']:.1f} slots in use | slots held {r['inv'][0]:.0f} and {r['inv'][1]:.0f}, peak {r['peak']}")


# PHI on our own sales: units / (days held x the item's daily volume)
argv = sys.argv[:]; sys.argv = argv[:1] + [L]
with contextlib.redirect_stdout(io.StringIO()):
    buys = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_losers.py"))["buys"]
sys.argv = argv
st_ = sqlite3.connect(f"file:{leandir}/state.db?mode=ro", uri=True); ph = {"stackable": [], "NX piece": [], "equip piece": []}
for b in buys:
    if b["kind"] not in ph or b["left"] or not b["sold"] or any(h == "NPC" for h, *_ in b["sold"]): continue
    days = max((max(x[3] for x in b["sold"]) - b["t"]) / 86400, 5 / 1440)
    if b["kind"] == "equip piece":
        r = st_.execute("SELECT ns FROM e_copy WHERE item = ? AND seller = ? AND abs(price - ?) < 1 AND t <= ? ORDER BY t DESC LIMIT 1", (b["item_id"], b.get("seller"), b["price_each"], b["t"] * 1000 + 600e3)).fetchone()
        v = r[0] / TAU if r and r[0] else 0
    else:
        v = float(volume(str(b["item_id"]), np.array([b["t"] / 86400 + 2440587.5]))[0])
    if v > 0: ph[b["kind"]].append(b["units"] / (days * v))
print(f"list price {FC.SELL:g} x fair; window {DAYS:.1f} days; our own sales: units sold a day as a share of the item's daily volume (one account, the store up about half the time)")
for k, v in ph.items():
    v = np.array(v); ph[k] = float(np.median(v)); print(f"  {k:12s} {len(v):3d} lots: quarter {np.quantile(v, .25):.2f}, middle {np.median(v):.2f}, three quarters {np.quantile(v, .75):.2f}")
print("  daily volume of what the rules look at (units a day): " + "; ".join(f"{k[:9]} quarter {K[k].V.quantile(.25):.1f}, middle {K[k].V.median():.1f}, three quarters {K[k].V.quantile(.75):.1f}" for k in KINDS))

MULT.update({KINDS[0]: 1.0, KINDS[2]: 1.0, KINDS[1]: ph["NX piece"] / ph["stackable"], KINDS[3]: ph["equip piece"] / ph["stackable"]})
print(f"  against a scroll's share, an NX item sells {MULT[KINDS[1]]:.1f} times and an equipment copy {MULT[KINDS[3]]:.0f} times as large a share of its volume: kept in every run below")
PHIS = (round(ph["stackable"] * np.log(2) * 1.5, 2), 0.25, 0.5)
if __name__ == "__main__":
  for phi in PHIS:
      CACHE.clear()
      print(f"\n===== our store sells {phi:g} of a scroll's daily volume (NX {phi * MULT[KINDS[1]]:.2f}, equipment {phi * MULT[KINDS[3]]:.1f} of theirs)")
      show("live S-curves", run({k: (0, 0) for k in KINDS}, phi, live=True))
      best = {KINDS[0]: (32, 500), KINDS[1]: (4, 1000), KINDS[2]: (0, 0), KINDS[3]: (4, 500)}
      score = lambda r: r["prof"] if r["peak"] <= PEAK else -1e18 + r["prof"] - 1e9 * r["peak"]
      cur = score(run(best, phi))
      for rnd in range(2):
          for k in KINDS:
              for a in AS:
                  for c in CS:
                      if (a, c) == best[k]: continue
                      r = run({**best, k: (a, c)}, phi); sc = score(r)
                      if sc > cur: cur, best = sc, {**best, k: (a, c)}
          print(f"  after round {rnd + 1}: " + "; ".join(f"{k[:9]} A {best[k][0]} C {best[k][1]:,}" for k in KINDS))
      r = run(best, phi); show("THE MOST SOLD, no account over 50 slots", r)
      for k in KINDS: print(f"    {k:36s} A {best[k][0]:<3} C {best[k][1]:>5,}: {len(lots_of(k, *best[k])) / DAYS:5.1f} buys a day")
      show("everything at or under 0.80 x fair (A 0, C 0)", run({k: (0, 0) for k in KINDS}, phi))
