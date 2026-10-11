"""Clean-room round 2: default market-maker backtest (SPEC.md v1) recomputed per key.

Written from SPEC.md and the DB only (engine.py / run.py NOT read). Reuses:
  - research/backtest/cleanroom/cr_cache.pkl (item_key.keyed sales, quote_events.pkl, quote_book.link_sales;
    seller columns already dropped),
  - quote_book.displaced_sales,
  - r2/vu_hard.pkl (my own no-look-ahead valid_until, vu_hard.py).
Keys never interact in the default run (no cap), so per-key simulation is exact.

Options (env):
  CR2_VU=hard|qb       book expiry: my hard rule (default) or quote_events' valid_until
  CR2_QUEUE=fix|dbl    queue consumed by what our lots did not take of the sale (fix, default) or by the
                       whole sale quantity (dbl: the pre-fix rule)
  CR2_FF=clean|all     fat-finger running median over unflagged earlier sales (clean) or all earlier sales
"""
import math
import os
import sys

import numpy as np
import pandas as pd

R = "/Users/sallyliu/MapleMarket"
sys.path.insert(0, R + "/research/deepdive/quotes")
import quote_book  # noqa: E402
sys.path.insert(0, R + "/research")
import mm_paths  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
T_END = 2461324.2639930556
T_START = T_END - 0.5
A, B, K, FEE = 1.0, 0.5, 10, 0.03
DELAY, REPRICE = 30 / 1440, 120 / 1440
PH = 10_000_000
# the sales counted twice in the snapshot cr_cache.pkl was built from (the 12:20 one, research_s1.db), found
# by content (review 1.7)
DROP_SALES = set(mm_paths.duplicate_sales(R + "/central/research_s1.db", expect=2))
LOG3 = math.log10(3)
OPT = dict(vu=os.environ.get("CR2_VU", "hard"), queue=os.environ.get("CR2_QUEUE", "fix"),
           ff=os.environ.get("CR2_FF", "clean"), fill=os.environ.get("CR2_FILL", "C2_chan"),
           timing=os.environ.get("CR2_TIMING", "mid"))


def universe(cat, is_cash, recharge, nostats, scrolled):
    if cat == "Pet" or recharge or nostats or scrolled:
        return None
    if cat in ("Etc", "Use", "Setup", "Cash") or (cat == "Equip" and is_cash == 1):
        return "fungible"
    if cat == "Equip":
        return "equip"
    return None


def load():
    d = pd.read_pickle(R + "/research/backtest/cleanroom/cr_cache.pkl")
    if OPT["vu"] == "hard":
        vu = pd.read_pickle(HERE + "/vu_hard.pkl")["vu"]
        d["ev"] = d["ev"].assign(valid_until=d["ev"].scan_id.map(vu))
    return d


def ff_flags(lp):
    flag = np.zeros(len(lp), bool)
    h = []
    for i, x in enumerate(lp):
        if len(h) >= 3 and abs(x - np.median(h)) > 1:
            flag[i] = True
            if OPT["ff"] == "all":
                h.append(x)
        else:
            h.append(x)
    return flag


class Item:
    def __init__(self, d, key):
        s = d["s"]
        s = s[(s.key == key) & ~s.id.isin(DROP_SALES)].copy()
        s["u"] = [universe(*a) for a in zip(s.category, s.is_cash, s.recharge, s.equip_nostats, s.scrolled)]
        s = s[s.u.notna()].sort_values(["t_seen", "id"]).reset_index(drop=True)
        s["pe"] = s.price_raw / s.bundle_size
        s["lp"] = np.log10(s.pe)
        s["ff"] = ff_flags(s.lp.values)
        self.s = s
        c = s[~s.ff]
        self.ct, self.clp = c.t_seen.values, c.lp.values
        e = d["ev"]
        e = e[e.key == key].copy()
        e["u"] = [universe(*a) for a in zip(e.category, e.is_cash, e.recharge, e.equip_nostats, e.scrolled)]
        e = e[e.u.notna() & (e.price_bundle < PH)]
        self.e_all = e.sort_values(["t", "listing_id"]).reset_index(drop=True)
        self.bk = self.e_all[self.e_all.liftable == 1]
        self.uni = (s.u.iloc[0] if len(s) else (e.u.iloc[0] if len(e) else None))
        self.name = s.item_name.iloc[0] if len(s) else (e.item_name.iloc[0] if len(e) else None)
        self.lifted = set()

    def nk(self, t):
        return int(np.searchsorted(self.ct, t, side="left"))

    def book(self, t, ch=None):
        e = self.bk
        e = e[(e.t < t) & ~(e.valid_until <= t) & (t - e.t <= 3 / 24 + 1e-12)]
        if self.lifted:
            e = e[~e.lineage_id.isin(self.lifted)]
        if ch is not None:
            e = e[e.channel == ch]
        return e

    def f(self, t):
        n = self.nk(t)
        if n == 0:
            return None
        x = self.clp[:n]
        S = float(np.median(x[-20:]))
        b = self.book(t)
        Q = float(np.percentile(np.log10(b.price_each.values), 20)) if len(b) >= 3 else None
        fl = 0.6 * S + 0.4 * Q if Q is not None else S
        xt = x[np.abs(x - np.median(x)) <= LOG3]
        sd = max(float(np.std(xt, ddof=1)) if len(xt) >= 2 else 0.0, 0.03)
        return dict(fair=10 ** fl, sig=sd * math.sqrt(1 + 1 / n), n=n, nb=len(b), S=S, Q=Q)

    def target(self, t, ch):
        f = self.f(t)
        cb = self.book(t, ch)
        tg = f["fair"] * 10 ** (B * f["sig"])
        cm = float(cb.price_each.min()) if len(cb) else None
        return (min(tg, cm - 1) if cm is not None else tg), f, cm, cb


def sim(d, key):
    it = Item(d, key)
    buys = []
    cand = it.e_all[(it.e_all.t >= T_START) & (it.e_all.t <= T_END) & (it.e_all.liftable == 1)]
    for t, g in cand.groupby("t", sort=True):
        if it.nk(t) < K:
            continue
        for r in g.sort_values(["price_each", "listing_id"]).itertuples():
            if r.lineage_id in it.lifted or r.qty_bundles < 1:
                continue
            tg, f, cm, _ = it.target(t, r.channel)
            thr = f["fair"] * 10 ** (-A * f["sig"])
            plan = math.ceil(tg - 1e-9)
            if r.price_each <= thr and (1 - FEE) * plan > r.price_each:
                u = int(r.qty_bundles * r.bundle_size)
                buys.append(dict(t=t, ch=r.channel, room=r.room, pe=r.price_each, units=u, cost=u * r.price_each,
                                 quote_id=r.quote_id, lineage=r.lineage_id, avail=int(r.qty_items), fair=f["fair"],
                                 sig=f["sig"], thr=thr, plan=plan, cm=cm, n=f["n"], nb=f["nb"],
                                 snipe=r.price_each < 0.25 * f["fair"]))
                it.lifted.add(r.lineage_id)
    res = dict(key=key, name=it.name, universe=it.uni, buys=len(buys))
    if not buys:
        res.update(units_bought=0, cost_bought=0.0, units_sold=0, realized=0.0, leftover_units=0,
                   leftover_cost=0.0, leftover_mark=0.0, net=0.0)
        return res, [], [], []
    disp = quote_book.displaced_sales(d["sl"], d["ev"], [(b["quote_id"], b["t"], b["units"], b["avail"]) for b in buys])
    lots, eps_out = [], []
    for i, b in enumerate(buys):
        tl = b["t"] + DELAY
        floor = b["pe"] / (1 - FEE) + 1
        eps = []
        e = tl
        while tl < T_END and e < T_END:
            it.lifted = {x["lineage"] for x in buys if x["t"] < e}
            tg, f, cm, cb = it.target(e, b["ch"])
            ask = math.ceil(max(floor, tg) - 1e-9)
            q = int(cb[cb.price_each <= ask].qty_items.sum())
            eps.append(dict(lot=i, k=len(eps), start=e, ask=ask, q=q, q0=q, cm=cm, fair=f["fair"], sig=f["sig"],
                            floor=floor, target=tg))
            e += REPRICE
        eps_out += eps
        lots.append(dict(i=i, b=b, eps=eps, left=b["units"]))
    s = it.s
    tape = s[s.kind.isin(["sold", "partial"])].copy()
    tape["qty"] = tape.quantity - tape.id.map(disp).fillna(0)
    tape = tape[tape.qty > 0]
    tape["mid"] = (tape.t_after + tape.t_seen) / 2
    if OPT["timing"] == "certain":     # epoch containing sold_after; sold_after >= t_list
        tape["mid"] = tape.t_after
    tape = tape.sort_values(["mid", "id"])
    fills = []
    for sr in tape.itertuples():
        qual = []
        for L in lots:
            if L["left"] <= 0 or not L["eps"] or sr.mid < L["eps"][0]["start"]:
                continue
            if OPT["fill"].endswith("_chan") and L["b"]["ch"] != sr.channel:
                continue
            ep = [E for E in L["eps"] if E["start"] <= sr.mid][-1]
            if sr.pe >= ep["ask"]:
                qual.append((L, ep))
        if not qual:
            continue
        passed = {L["i"]: (sr.qty if OPT["fill"].startswith("A_") else max(0, sr.qty - ep["q"])) for L, ep in qual}
        given = 0
        for L, ep in qual:  # lots are in buy order (FIFO)
            u = min(L["left"], passed[L["i"]] - given, sr.qty - given)
            if u <= 0:
                continue
            L["left"] -= u
            given += u
            fills.append(dict(lot=L["i"], sale_id=int(sr.id), t_credit=sr.t_seen, mid=sr.mid,
                              t_after=sr.t_after, units=u, ask=ep["ask"], sale_pe=sr.pe, epoch=ep["k"],
                              pnl=u * ((1 - FEE) * ep["ask"] - L["b"]["pe"])))
        for L, ep in qual:
            use = sr.qty - given if OPT["queue"] == "fix" else sr.qty
            ep["q"] -= min(ep["q"], use)
    it.lifted = {b["lineage"] for b in buys}
    fe = it.f(T_END)
    mark_u = (1 - FEE) * fe["fair"] * 10 ** (-fe["sig"])
    lu = sum(L["left"] for L in lots)
    lc = sum(L["left"] * L["b"]["pe"] for L in lots)
    realized = sum(x["pnl"] for x in fills)
    lot_pnl = []
    for L in lots:
        lot_pnl.append(sum(x["pnl"] for x in fills if x["lot"] == L["i"]) + L["left"] * (mark_u - L["b"]["pe"]))
    net = realized + lu * mark_u - lc
    res.update(units_bought=sum(b["units"] for b in buys), cost_bought=sum(b["cost"] for b in buys),
               units_sold=sum(x["units"] for x in fills), realized=realized, leftover_units=lu, leftover_cost=lc,
               leftover_mark=lu * mark_u, net=net, mark_per_unit_end=mark_u, fair_end=fe["fair"], sigma_end=fe["sig"],
               net_ex_largest_trade=net - max(0.0, max(lot_pnl)), largest_trade_pnl=max(lot_pnl),
               snipe_buys=sum(b["snipe"] for b in buys),
               net_ex_snipes=net - sum(p for p, L in zip(lot_pnl, lots) if L["b"]["snipe"]),
               tape_sales_filled=len({x["sale_id"] for x in fills}), fills=len(fills),
               displaced_sales=len(disp), displaced_items=float(sum(disp.values())))
    # most capital at once
    ev_ = [(b["t"], b["cost"]) for b in buys] + [(x["t_credit"], -x["units"] * buys[x["lot"]]["pe"]) for x in fills]
    ev_.sort(key=lambda z: (z[0], -z[1]))
    cap, mx = 0.0, 0.0
    for _, dv in ev_:
        cap += dv
        mx = max(mx, cap)
    res["max_capital"] = mx
    for b, p in zip(buys, lot_pnl):
        b["lot_pnl"] = p
    return res, buys, fills, eps_out


def hrs(t):
    return (t - T_START) * 24


if __name__ == "__main__":
    keys = sys.argv[1:]
    d = load()
    rows, ab, af = [], [], []
    for key in keys:
        res, buys, fills, eps = sim(d, key)
        rows.append(res)
        ab += [dict(key=key, **b) for b in buys]
        af += [dict(key=key, **x) for x in fills]
        print(f"\n=== {key} {res['name']} ({res['universe']}) opts={OPT} ===")
        for i, b in enumerate(buys):
            print(f"  buy#{i} {hrs(b['t']):6.3f}h ch{b['ch']} q {b['quote_id']} pe {b['pe']:.4f} x{b['units']} "
                  f"fair {b['fair']:.3f} sig {b['sig']:.4f} thr {b['thr']:.3f} plan {b['plan']} cm {b['cm']} "
                  f"n {b['n']} nb {b['nb']}{' SNIPE' if b['snipe'] else ''} lot_pnl {b['lot_pnl']:.1f}")
        for x in fills:
            print(f"  fill lot#{x['lot']} sale {x['sale_id']} mid {hrs(x['mid']):6.3f}h credit {hrs(x['t_credit']):6.3f}h "
                  f"u {x['units']} ask {x['ask']} sale_pe {x['sale_pe']:.2f} ep {x['epoch']} pnl {x['pnl']:.2f}")
        for E in eps:
            if E["q0"]:
                print(f"  epoch lot#{E['lot']}.{E['k']} {hrs(E['start']):6.3f}h ask {E['ask']} q_ahead {E['q0']} left {E['q']}")
        print("  " + ", ".join(f"{k}={v:,.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in res.items()))
    suf = os.environ.get("CR2_SUF", "")
    pd.DataFrame(rows).to_csv(HERE + f"/items{suf}.csv", index=False)
    pd.DataFrame(ab).to_csv(HERE + f"/buys{suf}.csv", index=False)
    pd.DataFrame(af).to_csv(HERE + f"/fills{suf}.csv", index=False)
