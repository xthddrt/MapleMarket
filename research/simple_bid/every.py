"""The simple bid at EVERY minimum profit, on everything (owner, 2026-12-21: "run multiple different parameters of minimum profit
needed for each category ... make sure you are including every single item and equipment variants ... even the ones we have on a
don't trade or held list. just everything ... find the minimum profit parameterization that truly maximizes the backtest profit").

bid = min(0.80 x list, 0.97 x store price(list) - M), list the lower of the two medians, refit every 15 minutes (run.py's).
Every offer read at or under 0.80 x list is a row with edge = 0.97 x store price(list) - price: at a minimum profit M it is
bought when edge >= M and no earlier read of the same offer had it (was < M). So the buys of any M are one mask:
    (was < M) & (M <= edge)
Scored on the average of the next 3 identical sales, a joke price among them at 3 x the typical one around it (real).
Left out: our own stores' and the blocked seller's offers, and copies that expire of an item that doesn't (another product).

    systemd-run --user --scope -p MemoryMax=4G .venv/bin/python research/simple_bid/every.py <out.npz>
"""
import math, os, sys, time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), ROOT, os.path.join(ROOT, "tools")]
import hashlib  # noqa: E402

import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import market_tape as T  # noqa: E402
import pricing as P  # noqa: E402
import trade_items as TI  # noqa: E402
from run import CAP, half_n, step_before, wmed  # noqa: E402

KINDS = list(P.KINDS)
JOKE = 3      # a sale counts at most this many times the typical price around it (real)
LISTS = ("on our buy lists", "held", "not-traded or never-buy list", "can't be resold (expires, or untradable after a trade)")


def main(out):
    t0 = time.time()
    s, q = T.sales(), T.quotes()
    S0, L = T.load("sales", ("id", "listing_id", "source", "quantity")), T.load("listings", ("expires_at", "listed_quantity", "item_id", "quantity", "bundle_size"))
    sc = T.load("scans", ("seller", "seller_id", "shop_id"))
    sellers = T.values("scans", "seller")
    code = {x: i for i, x in enumerate(sellers)}
    recode = np.array([code.get(x, -2) for x in T.values("sales", "seller")] + [-3])
    ours = {i for x, i in code.items() if x.lower() in {o.lower() for o in TI.OUR_SELLERS}}
    with T.meta() as db:
        info = {i: r for i, *r in db.execute("SELECT item_id, name, category, is_cash, nx_period_days, untradeable FROM game_items")}
        limited = TI.time_limited_ids(db)
        nx_no = {i for i, u in db.execute("SELECT item_id, MAX(untradable) FROM nx_trade_reads GROUP BY item_id") if u}
        listed = set(TI.buy_ids(db)) - nx_no
    exp = np.isfinite(T.num(L["expires_at"]))
    perm = np.unique(np.asarray(L["item_id"])[(np.asarray(L["listed_quantity"]) > 0) & ~exp])
    ps = np.searchsorted(np.asarray(S0["id"]), s["id"])
    lid = np.asarray(S0["listing_id"])[ps].astype(np.int64)
    sexp = np.where(lid > 0, exp[np.maximum(lid, 1) - 1], False)
    seller_s = recode[s["seller"]]
    own = np.asarray(S0["source"])[ps] == T.values("sales", "source").index("own")
    ks = (s["group"] != 0) & ~(sexp & np.isin(s["item"], perm)) & ~(np.isin(seller_s, list(ours)) & ~own & (s["t"] >= s["t"][own].min()))
    a, b = np.asarray(sc["seller_id"]).astype(np.int64), np.asarray(sc["shop_id"]).astype(np.int64)
    o = np.lexsort((np.arange(len(a)), b, a))
    first = np.ones(len(a), bool)
    first[o[1:]] = (a[o][1:] != a[o][:-1]) | (b[o][1:] != b[o][:-1])
    first |= (a <= 0) | (b <= 0)
    qexp = exp[q["id"].astype(np.int64) - 1]
    kq = (q["group"] != 0) & ~(qexp & np.isin(q["item"], perm)) & first[q["scan_id"].astype(np.int64) - 1]
    pool, to = {}, {}
    for i, (n, c, x, d, _) in info.items():
        if x:
            to[i] = pool.setdefault((n, c, d), i)

    def pooled(g, eq):
        u, inv = np.unique(g, return_inverse=True)
        return np.where(eq, g, np.array([to.get(int(i), int(i)) for i in u])[inv])
    sg, st, sl, sit, ssel = pooled(s["group"][ks], s["equip"][ks]), s["t"][ks], s["lp"][ks], s["item"][ks], seller_s[ks]
    sq = np.maximum(np.asarray(S0["quantity"])[ps][ks], 1)
    o = np.lexsort((st, sg)); sg, st, sl, sit, ssel, sq = (x[o] for x in (sg, st, sl, sit, ssel, sq))
    G, ga, gn = np.unique(sg, return_index=True, return_counts=True)
    qg = pooled(q["group"][kq], q["equip"][kq])
    k = np.isin(qg, G); qi, qg = np.flatnonzero(kq)[k], qg[k]
    o = np.lexsort((q["id"][qi], q["t"][qi], qg)); qi, qg = qi[o], qg[o]
    qt, ql, qid, qsc = q["t"][qi], q["lp"][qi], q["id"][qi].astype(np.int64), q["scan_id"][qi].astype(np.int64) - 1
    qsel, qacc = np.asarray(sc["seller"])[qsc], np.asarray(sc["seller_id"])[qsc]
    qq, qbn = np.asarray(L["quantity"])[qid - 1], np.asarray(L["bundle_size"])[qid - 1]
    del q, s, exp, qexp, first
    qa, qb = np.searchsorted(qg, G, "left"), np.searchsorted(qg, G, "right")
    skip = np.isin(qsel, list(ours)) | np.isin(qacc, list(TI.BLOCKED_SELLER_IDS))
    off = np.load(os.path.join(T.DEST, "listings", "serial.off.npy"), mmap_mode="r")
    blob = np.memmap(os.path.join(T.DEST, "listings", "serial.bin"), np.uint8, "r")
    serial = lambda j: EF.serial_key(bytes(blob[off[j]:off[j + 1]]).decode())   # noqa: E731
    fixed = {int.from_bytes(hashlib.blake2b(k.encode(), digest_size=8).digest(), "little", signed=True): h for k, h in F.SALES_HALF_FIXED.items()}
    print(f"{len(st):,} sales, {len(qt):,} quotes of {len(G):,} things with a sale ({time.time() - t0:.0f} s)", flush=True)
    C = {k: [] for k in ("g", "item", "kind", "list", "lid", "t", "each", "raw", "units", "lower", "n", "edge", "was", "avg", "uavg", "med", "nx", "wait", "later")}
    for gi, g in enumerate(G.tolist()):
        i0, i1, j0, j1 = ga[gi], ga[gi] + gn[gi], qa[gi], qb[gi]
        if j0 == j1:
            continue
        it = int(sit[i0]); inf = info.get(it) or ["?", None, None, None, None]
        kind = P.fair_kind(it, inf[1], inf[2]); prem = math.log10(P.KINDS[kind]["premium"]); eq = kind == "Equipment"
        gt, gl, ht, hl, gs, gq = st[i0:i1], sl[i0:i1], qt[j0:j1], ql[j0:j1], ssel[i0:i1], sq[i0:i1]
        J = np.arange(j0, j1)
        if it in F.PRICE_MAX:
            m = math.log10(F.PRICE_MAX[it]); w = gl <= m; gt, gl, gs, gq = gt[w], gl[w], gs[w], gq[w]; w = hl <= m; ht, hl, J = ht[w], hl[w], J[w]
        r = step_before(ht)
        ns_i = np.searchsorted(gt, r, "right")
        z = gt[0]; pre = np.cumsum(2.0 ** (gt - z)); Sof = np.full(len(gt) + 1, np.nan)
        # (S after k sales, only where an offer could be under the cap on the dearest sale of the last 60)
        for k in np.unique(ns_i[ns_i > 0]).tolist():
            Sof[k] = wmed(gl[max(0, k - 60):k], fixed.get(g) or half_n(pre[k - 1] * 2.0 ** -(gt[k - 1] - z), F.SALES))
        S = Sof[ns_i]
        with np.errstate(invalid="ignore"):
            cand = np.flatnonzero((ns_i > 0) & (hl <= S + math.log10(CAP) + 1e-9) & ~skip[J])
        if not len(cand):
            continue
        zq = ht[0]; preq = np.cumsum(2.0 ** (ht - zq)); Qof, had = {}, {}
        price = 10 ** gl
        seen = {}

        def real(x):
            """What sale x counts for: its price, at most JOKE x the typical one around it (the 21 sales nearest it, by units:
            a scroll of 1,000 "sold" once at 500,000, one spore at 220,000 among stacks at 50)."""
            if x not in seen:
                a_ = max(0, min(x - 10, len(gt) - 21)); v, u = price[a_:a_ + 21], gq[a_:a_ + 21]
                o_ = np.argsort(v); c_ = np.cumsum(u[o_])
                seen[x] = min(price[x], JOKE * v[o_][np.searchsorted(c_, c_[-1] / 2)])
            return seen[x]
        tag = 3 if it in limited or it in nx_no or (inf[4] or 0) else 2 if (it in EF.excluded() if eq else it not in listed) else 1 if it in TI.HOLD_IDS else 0
        for c in cand.tolist():
            m = int(np.searchsorted(ht, r[c], "right")); lo = S[c]
            if m:
                if m not in Qof:
                    Qof[m] = wmed(hl[max(0, m - 300):m], half_n(preq[m - 1] * 2.0 ** -(ht[m - 1] - zq), F.QUOTES)) - prem
                lo = min(lo, Qof[m])
            lower, each = 10 ** lo, 10 ** hl[c]
            if each > CAP * lower * (1 + 1e-9):
                continue
            edge = (1 - P.FEE) * P.store_price(lower) - each
            if edge < 0:
                continue
            j, t = int(J[c]), ht[c]
            sk = serial(qid[j] - 1) if eq else None
            key = sk or (int(qsel[j]), round(each, 4))
            last, scan_was, cnt, best = had.get(key, (-9, None, 0, {}))
            cnt = cnt + 1 if scan_was == qsc[j] else 1
            if t - last > 1:
                best = {}
            was = best.get(cnt, -1.0)
            best[cnt] = max(was, edge); had[key] = (t, qsc[j], cnt, best)
            if edge <= was:
                continue
            i = int(np.searchsorted(gt, t, "right")); x = i; nx = []; k = int(ns_i[c])
            while x < len(gt) and len(nx) < 3:             # (the next identical sales, not this offer's own)
                if not (gs[x] == qsel[j] and abs(price[x] / each - 1) < 1e-6 and gt[x] <= t + 7):
                    nx.append(x)
                x += 1
            B, Q = max(1, int(qbn[j])), int(qq[j])
            pn = np.array([real(x) for x in nx]); w = gq[nx]
            for a_, v in (("g", g), ("item", it), ("kind", KINDS.index(kind)), ("list", tag), ("lid", qid[j]), ("t", t), ("each", each), ("raw", price[nx].mean() if nx else np.nan),
                          ("units", 1 if eq or kind == "Stars" else max(B, Q // B * B)), ("lower", lower), ("n", k), ("edge", edge), ("was", was),
                          ("avg", pn.mean() if nx else np.nan), ("uavg", (pn * w).sum() / w.sum() if nx else np.nan), ("med", np.median(pn) if nx else np.nan),
                          ("nx", len(nx)), ("wait", gt[nx[0]] - t if nx else np.nan), ("later", len(gt) - i)):
                C[a_].append(v)
        if gi % 4000 == 0:
            print(f"  {gi:,} / {len(G):,}, {len(C['g']):,} rows ({time.time() - t0:.0f} s)", flush=True)
    A = {k: np.asarray(v) for k, v in C.items()}
    np.savez(out, frm=st.min(), to=qt.max(), **A)
    print(f"{len(A['g']):,} rows ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main(sys.argv[1])
