"""Is one sale speed per kind fair to every N? (owner, 2026-12-01: "the equipments is incorrect. with A being zero ...
you are grouping all N values in one ... probably true for all items and N values"). By N: what became of EVERY real buy
(speed_fit.py's lots are the ones that sold: the unsold were left out), and what the replay's speed says for the same
lots; then the equipment offers the rule would buy, by N: judged profit, losers, never resold.

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python by_n_check.py <repo> <cache dir> <equipment scratch> <lean state.db folder>
"""
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
import speed_fit as SF
SS = TB.SS

BUCK = {"stackable": (0, 50, 150, 500, 1e9), "NX piece": (0, 20, 60, 200, 1e9), "equip piece": (0, 3, 6, 12, 25, 1e9)}
KI = {"stackable": 0, "NX piece": 1, "equip piece": 3}


def count_n(key, t):
    """The rule's N of a scroll or NX item: its sales up to t, each weighing half as much every 4 days."""
    if key not in SS.SALES: return 0.0
    T = SS.SALES[key][0]; T = T[T <= t]
    return float((2.0 ** (-(t - T) / FC.HALF_D)).sum())


end = max(x[3] for b in SS.buys for x in b["sold"])
rows = {k: [] for k in BUCK}
for b in SS.buys:
    k = b["kind"]
    if k not in rows: continue
    jd = b["t"] / 86400 + 2440587.5
    if k == "equip piece":
        r = SS.st_.execute("SELECT ns FROM e_copy WHERE item = ? AND seller = ? AND abs(price - ?) < 1 AND t <= ? ORDER BY t DESC LIMIT 1", (b["item_id"], b.get("seller"), b["price_each"], b["t"] * 1000 + 600e3)).fetchone()
        n = float(r[0]) if r and r[0] else np.nan; v = n / SS.TAU
    else:
        n = count_n(str(b["item_id"]), jd); v = float(SS.volume(str(b["item_id"]), np.array([jd]))[0])
    store = [x for x in b["sold"] if x[0] != "NPC"]; npc = any(x[0] == "NPC" for x in b["sold"]); done = not b["left"] and not npc
    t1 = max((x[3] for x in store), default=np.nan)
    rows[k].append(dict(n=n, v=v, u=b["units"], days=(end - b["t"]) / 86400, done=done, npc=npc, left=b["left"] > 0,
                        wall=(t1 - b["t"]) / 3600 if done else np.nan, open=max(SF.open_s(b["t"], t1), 300) / 3600 if done else np.nan,
                        cost=b["units"] * b["price_each"], got=b["got"], stuck=b["left"] * b["price_each"]))

print(f"EVERY real buy by N (the rule's N at the buy; equipment: identical sales). 'old' = bought 3+ days before the log's end ({SF.OPEN:.0%} of the time the store was open)")
print("  N | buys | no N found | old | of the old: sold in the store within 24 h, 72 h, to the NPC, still held | sold lots: mean, middle open-store hours | the replay's hours for them | profit of the sold | cost still held")
for k, R in rows.items():
    nn = np.array([r["n"] for r in R]); print(f" {k}: {len(R)} buys, {int(np.isnan(nn).sum())} with no N")
    for lo, hi in zip(BUCK[k][:-1], BUCK[k][1:]):
        g = [r for r in R if lo <= r["n"] < hi]
        if not g: continue
        old = [r for r in g if r["days"] >= 3]; sold = [r for r in g if r["done"]]
        sh = lambda f: f"{np.mean([f(r) for r in old]):4.0%}" if old else "   -"
        h = np.array([r["open"] for r in sold]); model = np.array([np.nan])      # (the replay now walks the market's real sales: speed_fit.py)
        print(f"   {lo:>4.0f}-{min(hi, 9999):<4.0f} | {len(g):3d} | {len(old):3d} | {sh(lambda r: r['done'] and r['wall'] <= 24)}, {sh(lambda r: r['done'] and r['wall'] <= 72)}, {sh(lambda r: r['npc'])}, {sh(lambda r: r['left'])} | "
              + (f"{h.mean():5.2f}, {np.median(h):5.2f} | {model.mean():5.2f}" if len(sold) else "    -,     - |     -") + f" | {sum(r['got'] - r['cost'] for r in sold) / 1e6:+.2f}M | {sum(r['stuck'] for r in g) / 1e6:.2f}M")

print("\nEQUIPMENT OFFERS the rule would buy in the 14 days, by N (a copy once): copies | spent | judged profit | losing copies, their loss | never resold, their cost | profit a copy | hours to the market's next identical sale: middle, and the share with none within 72 h")
EQ = [x for x in TB.C2 if x[1] == 3]; NB = (0, 1, 2, 3, 6, 12, 25, 1e9)
for a, c in ((1, 3000), (2, 1500), (3, 1500)):
    seen, got = set(), []
    for t, ki, key, u, ug, pc, v, ft, nn, cid, lv, tab, lim, fcut in EQ:
        if cid in seen or u * (0.8 * ft * (nn / (nn + a) if nn + a > 0 else 1.0) - pc) < c: continue
        seen.add(cid); got.append((nn, pc, ug, TB.NEXT_H[key]))
    G = np.array(got); print(f" A {a}, C {c:,}: {len(G)} copies ({len(G) / TB.DAYS:.1f} a day), spent {G[:, 1].sum() / 1e6:.2f}M, judged profit {FC.M(G[:, 2].sum())}")
    for lo, hi in zip(NB[:-1], NB[1:]):
        m = (G[:, 0] >= lo) & (G[:, 0] < hi)
        if not m.any(): continue
        n_, p_, g_, h_ = G[m].T; lose = g_ < 0; never = np.isclose(g_, -p_); h_ = np.where(np.isnan(h_), np.inf, h_)
        print(f"   N {lo:>2.0f}-{min(hi, 999):<3.0f} | {m.sum():4d} | {p_.sum() / 1e6:6.2f}M | {FC.M(g_.sum())} | {lose.sum():3d}, {g_[lose].sum() / 1e6:+.2f}M | {never.sum():3d}, {p_[never].sum() / 1e6:.2f}M | {g_.mean():9,.0f} | {np.median(h_):5.1f}, {(h_ > 72).mean():4.0%}")
