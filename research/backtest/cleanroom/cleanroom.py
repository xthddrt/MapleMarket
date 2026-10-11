"""Clean-room recompute of the default market-maker backtest (SPEC.md v1) for a few keys.

Written from SPEC.md only (engine.py / run.py not read). Reuses research/deepdive helpers:
quote_book (quote_events.pkl, link_sales, displaced_sales), item_identity (keyed: stat bucket keys).
Per-key simulation is exact for the default run: keys never interact (no capital / inventory cap).

Usage: .venv/bin/python research/backtest/cleanroom/cleanroom.py [key ...]
Options via env: CR_NTRIM=1 -> sigma's n counted after trimming (default: before, see notes).
"""
import math
import os
import pickle
import sqlite3
import sys

import numpy as np
import pandas as pd

REPO = "/Users/sallyliu/MapleMarket"
DD = REPO + "/research/deepdive"
sys.path.insert(0, DD + "/quotes")
sys.path.insert(0, DD + "/item_identity")
import quote_book  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))
CACHE = OUT + "/cr_cache.pkl"
# the 2026-10-10 12:20 snapshot this clean room was written for (T_END below, cr_cache.pkl): research.db then,
# research_s1.db now (the current research.db is another snapshot, with renumbered sale ids)
DB_URI = f"file:{REPO}/central/research_s1.db?mode=ro"

T_END = 2461324.2639930556
T_START = T_END - 0.5
A, B, K, FEE = 1.0, 0.5, 10, 0.03
DELAY = 30 / 1440
REPRICE = 120 / 1440
PLACEHOLDER = 10_000_000
sys.path.insert(0, REPO + "/research")
import mm_paths  # noqa: E402
# the sales counted twice, found by content (review 1.7: ids are renumbered between snapshots)
DROP_SALES = set(mm_paths.duplicate_sales(DB_URI, expect=2))
LOG3 = math.log10(3)
FUNGIBLE_CATS = {"Etc", "Use", "Setup", "Cash"}

SUF = os.environ.get("CR_SUFFIX", "")
OPT = dict(ntrim=os.environ.get("CR_NTRIM") == "1",
           book_all_rows=os.environ.get("CR_BOOK_ALL") == "1",   # include non-liftable non-placeholder rows
           ceil_after_floor=os.environ.get("CR_CEIL_AFTER") != "0",
           q_keep_lifted=os.environ.get("CR_Q_KEEP_LIFTED") == "1")   # Q (fair) ignores our lifts; cm/queue still exclude


# ------------------------------------------------------------------ data
def build():
    if os.path.exists(CACHE):
        return pd.read_pickle(CACHE)
    import item_key
    db = sqlite3.connect(DB_URI, uri=True)
    s, q = item_key.keyed(db)
    ev = pd.read_pickle(DD + "/quotes/quote_events.pkl")
    sl = quote_book.link_sales(db, ev)
    # attach my stat-bucket key + universe flags to every quote observation (by listing_id)
    qk = q.set_index("listing_id")[["key", "scrolled", "equip_nostats", "recharge"]]
    ev = ev.join(qk, on="listing_id")
    ev = ev.drop(columns=["seller", "who", "stats"])
    s = s.drop(columns=["seller"])
    d = dict(s=s, ev=ev, sl=sl)
    pd.to_pickle(d, CACHE)
    return d


def universe(cat, is_cash, recharge, nostats, scrolled):
    if cat == "Pet" or recharge or nostats or scrolled:
        return None
    if cat in FUNGIBLE_CATS or (cat == "Equip" and is_cash == 1):
        return "fungible"
    if cat == "Equip":
        return "equip"
    return None


def fat_finger(lp):
    """running-median flag on a key's sales in t_seen order (>= 3 earlier unflagged, > 1 decade off)."""
    flag = np.zeros(len(lp), bool)
    h = []
    for i, x in enumerate(lp):
        if len(h) >= 3 and abs(x - np.median(h)) > 1:
            flag[i] = True
        else:
            h.append(x)
    return flag


class Key:
    def __init__(self, d, key):
        self.key = key
        s = d["s"]
        s = s[(s.key == key) & ~s.id.isin(DROP_SALES)].copy()
        s["u"] = [universe(c, ic, r, n, sc) for c, ic, r, n, sc in
                  zip(s.category, s.is_cash, s.recharge, s.equip_nostats, s.scrolled)]
        s = s[s.u.notna()].sort_values(["t_seen", "id"]).reset_index(drop=True)
        s["pe"] = s.price_raw / s.bundle_size
        s["lp"] = np.log10(s.pe)
        s["ff"] = fat_finger(s.lp.values)
        self.sales = s
        self.uni = s.u.iloc[0] if len(s) else None
        self.name = s.item_name.iloc[0] if len(s) else None
        c = s[~s.ff]
        self.clean_t = c.t_seen.values
        self.clean_lp = c.lp.values
        ev = d["ev"]
        ev = ev[ev.key == key].copy()
        ev["u"] = [universe(c, ic, r, n, sc) for c, ic, r, n, sc in
                   zip(ev.category, ev.is_cash, ev.recharge, ev.equip_nostats, ev.scrolled)]
        ev = ev[ev.u.notna()]
        ev = ev[ev.price_bundle < PLACEHOLDER]
        self.ev_all = ev.sort_values(["t", "listing_id"]).reset_index(drop=True)
        self.book_ev = self.ev_all if OPT["book_all_rows"] else self.ev_all[self.ev_all.liftable == 1]
        self.lifted = set()          # lineage ids
        self.sl = d["sl"]

    def n_known(self, t):
        return int(np.searchsorted(self.clean_t, t, side="left"))

    def book(self, t, channel=None, keep_lifted=False):
        e = self.book_ev
        e = e[(e.t < t) & ~(e.valid_until <= t) & ((t - e.t) * 24 <= 3.0)]   # NaN valid_until: never superseded
        if self.lifted and not keep_lifted:
            e = e[~e.lineage_id.isin(self.lifted) & ~e.quote_id.isin(self.lifted)]
        if channel is not None:
            e = e[e.channel == channel]
        return e

    def fair(self, t, keep_lifted=None, s_only=False):
        if keep_lifted is None:
            keep_lifted = OPT["q_keep_lifted"]
        n = self.n_known(t)
        x = self.clean_lp[:n]
        if n == 0:
            return None
        S = float(np.median(x[-20:]))
        bk = self.book(t, keep_lifted=keep_lifted)
        if len(bk) >= 3 and not s_only:
            Q = float(np.percentile(np.log10(bk.price_each.values), 20))
            fl = 0.6 * S + 0.4 * Q
        else:
            Q = None
            fl = S
        med = np.median(x)
        xt = x[np.abs(x - med) <= LOG3]
        sd = float(np.std(xt, ddof=1)) if len(xt) >= 2 else 0.0
        sd = max(sd, 0.03)
        nn = len(xt) if OPT["ntrim"] else n
        sig = sd * math.sqrt(1 + 1 / nn)
        return dict(fair=10 ** fl, sig=sig, S=S, Q=Q, nbook=len(bk), n=n)

    def ask_raw(self, t, channel):
        f = self.fair(t)
        cb = self.book(t, channel)
        target = f["fair"] * 10 ** (B * f["sig"])
        cm = float(cb.price_each.min()) if len(cb) else None
        a = min(target, cm - 1) if cm is not None else target
        return a, f, cm, cb


# ------------------------------------------------------------------ simulation
def simulate(d, key, verbose=True):
    k = Key(d, key)
    buys = []
    # usable scans inside the window: buy candidates are this key's liftable observations
    cand = k.ev_all[(k.ev_all.t >= T_START) & (k.ev_all.t <= T_END) & (k.ev_all.liftable == 1)]
    for t, g in cand.groupby("t", sort=True):
        if k.n_known(t) < K:
            continue
        for _, r in g.sort_values(["price_each", "listing_id"]).iterrows():
            if r.lineage_id in k.lifted or r.quote_id in k.lifted:
                continue
            if r.qty_bundles < 1:
                continue
            a_raw, f, cm, _ = k.ask_raw(t, r.channel)
            thr = f["fair"] * 10 ** (-A * f["sig"])
            planned = math.ceil(a_raw - 1e-9)
            if r.price_each <= thr and (1 - FEE) * planned > r.price_each:
                units = int(r.qty_bundles * r.bundle_size)
                buys.append(dict(t=t, ch=r.channel, pe=r.price_each, bundle=r.bundle_size, bundles=int(r.qty_bundles),
                                 units=units, cost=units * r.price_each, quote_id=r.quote_id, lineage=r.lineage_id,
                                 qty_items=int(r.qty_items), fair=f["fair"], sig=f["sig"], thr=thr, planned=planned,
                                 cm=cm, nbook=f["nbook"], n=f["n"], snipe=r.price_each < 0.25 * f["fair"]))
                k.lifted.add(r.lineage_id)
    if not buys:
        return dict(key=key, name=k.name, universe=k.uni, buys=0, units_bought=0, cost_bought=0.0, units_sold=0,
                    realized=0.0, leftover_units=0, leftover_cost=0.0, leftover_mark=0.0, net=0.0), [], [], []
    # displaced sales
    lifts =[(b["quote_id"], b["t"], b["units"], b["qty_items"]) for b in buys]
    disp = quote_book.displaced_sales(k.sl, d["ev"], lifts) if lifts else {}
    # lots and their epochs (fair / book with all lifts made before the epoch start)
    buy_t = {b["lineage"]: b["t"] for b in buys}
    lots = []
    for i, b in enumerate(buys):
        tl = b["t"] + DELAY
        if not tl < T_END:
            lots.append(dict(i=i, b=b, epochs=[], left=b["units"]))
            continue
        floor = b["pe"] / (1 - FEE) + 1
        eps = []
        e = tl
        while e < T_END:
            k.lifted = {lin for lin, tb in buy_t.items() if tb <= e}
            a_raw, f, cm, cb = k.ask_raw(e, b["ch"])
            ask = math.ceil(max(floor, a_raw) - 1e-9) if OPT["ceil_after_floor"] else max(floor, math.ceil(a_raw - 1e-9))
            qa = int(cb[cb.price_each <= ask].qty_items.sum())
            eps.append(dict(start=e, end=min(e + REPRICE, T_END), ask=ask, queue=qa, cm=cm, fair=f["fair"], sig=f["sig"]))
            e += REPRICE
        lots.append(dict(i=i, b=b, epochs=eps, left=b["units"]))
    # tape
    s = k.sales
    tape = s[s.kind.isin(["sold", "partial"])].copy()
    tape["qty"] = tape.quantity - tape.id.map(disp).fillna(0)
    tape = tape[tape.qty > 0]
    tape["mid"] = (tape.t_after + tape.t_seen) / 2
    tape = tape.sort_values(["mid", "id"])
    fills = []
    for _, sr in tape.iterrows():
        rem = sr.qty
        qual = []
        for L in lots:
            if L["left"] <= 0 or not L["epochs"]:
                continue
            if L["b"]["ch"] != sr.channel:
                continue
            ep = next((E for E in L["epochs"] if E["start"] <= sr.mid < E["start"] + REPRICE), None)
            if ep is None or sr.mid < L["epochs"][0]["start"]:
                continue
            if sr.pe >= ep["ask"]:
                qual.append((L, ep))
        if not qual:
            continue
        passed = {}
        for L, ep in qual:
            take_q = min(ep["queue"], sr.qty)
            passed[L["i"]] = sr.qty - take_q
            ep["queue"] -= take_q
        given = 0
        for L, ep in sorted(qual, key=lambda x: x[0]["b"]["t"]):
            avail = min(passed[L["i"]] - given, rem)
            if avail <= 0:
                continue
            u = min(L["left"], avail)
            if u <= 0:
                continue
            L["left"] -= u
            rem -= u
            given += u
            fills.append(dict(lot=L["i"], sale_id=int(sr.id), t_credit=sr.t_seen, mid=sr.mid, units=u, ask=ep["ask"],
                              sale_pe=sr.pe, pnl=u * ((1 - FEE) * ep["ask"] - L["b"]["pe"])))
    # end
    k.lifted = set(buy_t)
    fe = k.fair(T_END)
    mark_u = (1 - FEE) * fe["fair"] * 10 ** (-fe["sig"])
    fS = k.fair(T_END, s_only=True)
    fK = k.fair(T_END, keep_lifted=True)
    mark_S_u = (1 - FEE) * fS["fair"] * 10 ** (-fS["sig"])
    mark_K_u = (1 - FEE) * fK["fair"] * 10 ** (-fK["sig"])
    realized = sum(f["pnl"] for f in fills)
    left_units = sum(L["left"] for L in lots)
    left_cost = sum(L["left"] * L["b"]["pe"] for L in lots)
    mark = left_units * mark_u
    res = dict(key=key, name=k.name, universe=k.uni, buys=len(buys), units_bought=sum(b["units"] for b in buys),
               cost_bought=sum(b["cost"] for b in buys), units_sold=sum(f["units"] for f in fills),
               realized=realized, leftover_units=left_units, leftover_cost=left_cost, leftover_mark=mark,
               net=realized + mark - left_cost,
               net_markS=realized + left_units * mark_S_u - left_cost, net_markQall=realized + left_units * mark_K_u - left_cost,
               fair_end_S=fS["fair"], fair_end_Qall=fK["fair"], fair_end=fe["fair"], sigma_end=fe["sig"], mark_per_unit=mark_u,
               tape_sales_filled=len({f["sale_id"] for f in fills}), snipes=sum(b["snipe"] for b in buys),
               displaced_sales=len(disp), displaced_items=sum(disp.values()))
    return res, buys, fills, lots


def fmt_t(t):
    return f"{(t - T_START) * 24:6.2f}h"


if __name__ == "__main__":
    keys = sys.argv[1:] or ["4010000", "4001009", "2022000", "4000063", "1082000|0", "1057020"]
    d = build()
    rows = []
    allb, allf = [], []
    for key in keys:
        res, buys, fills, lots = simulate(d, key)
        rows.append(res)
        for b in buys:
            allb.append(dict(key=key, **{k: v for k, v in b.items()}))
        for f in fills:
            allf.append(dict(key=key, **f))
        print(f"\n=== {key} {res['name']} ({res['universe']}) ===")
        for i, b in enumerate(buys):
            print(f"  buy#{i} {fmt_t(b['t'])} ch{b['ch']:.0f} quote {b['quote_id']} pe {b['pe']:.4f} x{b['units']} "
                  f"(bundle {b['bundle']}) fair {b['fair']:.3f} sig {b['sig']:.4f} thr {b['thr']:.3f} "
                  f"plan {b['planned']} cm {b['cm']} snipe {b['snipe']}")
        for f in fills:
            print(f"  fill lot#{f['lot']} sale {f['sale_id']} credit {fmt_t(f['t_credit'])} units {f['units']} "
                  f"ask {f['ask']} pnl {f['pnl']:.2f}")
        print("  " + ", ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in res.items()))
    pd.DataFrame(rows).to_csv(OUT + f"/cr_items{SUF}.csv", index=False)
    pd.DataFrame(allb).to_csv(OUT + f"/cr_buys{SUF}.csv", index=False)
    pd.DataFrame(allf).to_csv(OUT + f"/cr_fills{SUF}.csv", index=False)
