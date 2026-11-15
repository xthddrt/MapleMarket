"""Run the market-maker backtest (SPEC.md as changed by SPEC_v2.md and the owner's v2 decisions) end to end.

    /Users/sallyliu/MapleMarket/.venv/bin/python /Users/sallyliu/MapleMarket/research/backtest/run.py
        [--no-cache] [--serial] [--fair NAME] [--out DIR]

--fair: the default run's fair price (engine.DEFAULT['fair'] unless given): v2 (stand-in) | v3 | blend | literal.
--out:  the output directory under research/backtest/ (default outputs).
Outputs: items_default.csv, trades_default.csv, epochs_default.csv, sellthrough_default.csv,
time_to_sell_default.csv, sellthrough_by_rule.csv, time_to_sell_by_rule.csv, grid.csv, variants.csv, history_sales.csv.gz, history_quotes.csv.gz, history_fair.csv.gz,
run_log.txt. No seller names anywhere.
"""
import copy
import hashlib
import io
import math
import multiprocessing as mp
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine  # noqa: E402
from engine import T_END, T_START, GROUPS  # noqa: E402
sys.path.insert(0, os.path.join(engine.RESEARCH, "optimize"))
import fill_check  # noqa: E402  (the A_rank capture table, fitted on listing intervals that end before T_START)

LOG = io.StringIO()
DATA = None
WIN_H = (T_END - T_START) * 24          # 12 h


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


FAIR = arg("--fair", engine.DEFAULT["fair"])
OUT = os.path.join(HERE, arg("--out", "outputs"))
assert os.path.abspath(OUT).startswith(HERE + os.sep), "outputs stay under research/backtest/"


def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg, flush=True)
    LOG.write(msg + "\n")


GRID = [dict(name=f"grid_a{a}_b{b}", a=a, b=b) for a in (0.5, 1.0, 1.5, 2.0) for b in (0.0, 0.5, 1.0, 1.5)]
VARIANTS = [
    dict(name="default"),
    dict(name="vol_frac_0.05", vol_frac=0.05),
    dict(name="vol_frac_0.20", vol_frac=0.20),
    dict(name="vol_frac_0.30", vol_frac=0.30),
    dict(name="vol_frac_0(=next_best_b1_check)", vol_frac=0.0),
    dict(name="buy_next_best(b0.5)", buy_rule="next_best", b=0.5),
    dict(name="buy_threshold_only(b0.5)", buy_rule="threshold_only", b=0.5),
    dict(name="buy_next_best(b1)", buy_rule="next_best"),
    dict(name="buy_threshold_only(b1)", buy_rule="threshold_only"),
    dict(name="fill_A_any", fill="A_any"),
    dict(name="fill_A_rank", fill="A_rank"),          # fill_table: fitted in main (cutoff T_START, review 1.1)
    dict(name="fill_A_rank_ask_cap_off", fill="A_rank", ask_cap=False),
    dict(name="fill_order_fifo(before_review_1.5)", fill_priority="fifo"),
    dict(name="engine_before_review_fixes", **engine.LEGACY),
    dict(name="fill_C2_any_x0.5", fill_scale=0.5),
    dict(name="timing_certain", timing="certain"),
    dict(name="tape_plus_sofs_le3h", sofs_tape=True),
    dict(name="tape_plus_sofs_le1h", sofs_tape=True, sofs_max_h=1.0),   # (sofs_max_h was ignored before: ENG-8)
    dict(name="fill_C2_chan", fill="C2_chan"),
    dict(name="fee_0pct", fee=0.0),
    dict(name="fee_5pct", fee=0.05),
    dict(name="K_5", K=5),
    dict(name="inventory_cap_100k", cap=100_000),
    dict(name="buy_cutoff_3h_before_end", buy_end=T_END - 3 / 24),
    dict(name="start_6h_into_window", buy_start=T_START + 6 / 24),
    dict(name="first_6h_scored_at_6h", buy_end=T_START + 6 / 24, horizon_end=T_START + 6 / 24),
    dict(name="data_lag_2min", data_lag_min=2.0),
    dict(name="valid_until_quote_book(v1)", valid_until="quote_book"),
    dict(name="fair_fallback_blend", fair_fallback="blend"),
    dict(name="fair_v1_blend", fair="blend"),
    dict(name="fair_v1_blend_next_best(b0.5)", fair="blend", buy_rule="next_best", b=0.5),
    dict(name="fair_v1_blend_threshold_only(b0.5)", fair="blend", buy_rule="threshold_only", b=0.5),
    dict(name="fair_v1_blend_q_keep_lifted", fair="blend", q_keep_lifted=True),
    dict(name="spec_v1_rules(blend,C2_chan,threshold_only,b0.5)", fair="blend", fill="C2_chan",
         buy_rule="threshold_only", b=0.5),
    dict(name="owner_literal_mean_std_ruleA", fair="literal", fill="A_any"),
    dict(name="owner_literal_mean_std_C2any(extra)", fair="literal"),
]
PARAM_COLS = ["a", "b", "K", "fee", "delay_min", "reprice_min", "buy_rule", "vol_frac", "fill", "ask_scope", "fill_scale", "timing",
              "sofs_tape", "sofs_max_h", "cap", "buy_start", "buy_end", "horizon_end", "fair", "fair_t_fit", "fair_fallback",
              "valid_until", "data_lag_min", "q_keep_lifted", "ask_cap", "fill_priority", "list_min_s", "scan_dedup"]


def _run_one(cfg):
    res = engine.run(DATA, cfg)
    rows = []
    for t in engine.totals(res):
        rows.append(dict({"run": res["cfg"]["name"]}, **{k: res["cfg"][k] for k in PARAM_COLS}, **t,
                         seconds=round(res["seconds"], 1)))
    return rows


def run_many(cfgs, serial=False):
    if serial:
        return [r for c in cfgs for r in _run_one(c)]
    try:
        ctx = mp.get_context("fork")
        with ctx.Pool(min(6, os.cpu_count() or 2)) as pool:
            out = pool.map(_run_one, cfgs)
        return [r for rows in out for r in rows]
    except Exception as e:                       # fall back to a serial run (same results, deterministic)
        log("  parallel run failed, running serially:", repr(e))
        return [r for c in cfgs for r in _run_one(c)]


def file_id(path):
    with open(path, "rb") as fh:
        h = hashlib.sha256(fh.read()).hexdigest()[:12]
    return f"{os.path.basename(path)} sha256 {h}, modified {time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(path)))}"


def try_fair(name):
    """Load and warm a fair object; returns (ok, message). Checks the documented API: predict(key, times) ->
    two arrays of len(times)."""
    try:
        m = engine.warm_fair_model(name, DATA)
        cut = engine.fair_cutoff(name)
        k = next(iter(DATA["keys"]))
        f, s = m.predict(k, np.array([T_END - 0.1, T_END]))
        assert len(np.asarray(f)) == 2 and len(np.asarray(s)) == 2
        mod = engine.FAIR_LOADERS.get(name, (None,))[0]
        src = file_id(os.path.join(engine.FAIRPRICE, mod + ".py")) if mod else "registered object"
        return True, (f"{name}: {src}; fit_info {getattr(m, 'fit_info', {}).get('smult', getattr(m, 'fit_info', {}).get('k', ''))}"
                      f"; fitted on data before {cut:.6f} (T_END - {(T_END - cut) * 24:.2f} h)")
    except Exception as e:                      # noqa: BLE001 (report and carry on without it)
        return False, f"{name}: not usable ({type(e).__name__}: {e})"


# ====================================================================================== checks
def check_invariants(res, data):
    """Independent re-checks of the default run (on top of the engine's inline assertions)."""
    cfg = res["cfg"]
    b, f = res["buys"], res["fills"]
    # 1. no lineage bought twice
    assert b.lineage_id.is_unique, "a lineage was bought twice"
    assert b.quote_id.is_unique
    # 2. every fill's ask >= floor, every fill after the lot's listing time, every lot sold <= bought
    lots = b.set_index("lot_id")
    ff = f.join(lots[["floor", "t", "units", "ch"]].rename(columns={"t": "t_buy", "units": "lot_units", "ch": "lot_ch"}),
                on="lot_id")
    assert (ff.ask >= ff.floor - 1e-9).all(), "a fill below its floor"
    assert (ff.ask * (1 - cfg["fee"]) > ff.cost).all(), "a fill at a loss after the fee"
    delay = max(cfg["delay_min"] / 1440, cfg["list_min_s"] / 86400)
    tau = ff.sale_mid if cfg["timing"] == "mid" else ff.sale_sold_after
    assert (tau >= ff.t_buy + delay - 1e-9).all(), "a fill before listing"
    # horizon_end: no fill credited after it (a sale counts once it is seen)
    assert (ff.t_credit <= cfg["horizon_end"] + 1e-9).all(), "a fill after horizon_end"
    assert (ff.sale_pe >= ff.ask - 1e-9).all(), "a fill from a sale below our ask"
    sold = ff.groupby("lot_id").units.sum()
    assert (sold <= lots.units.reindex(sold.index) + 1e-6).all(), "a lot sold more than it held"
    # 3. no sale used beyond its quantity (after displaced items are removed)
    s = data["sales"].set_index("id")
    per_sale = f.groupby("sale_id").units.sum()
    disp = pd.Series(res["displaced"], dtype=float)
    avail = s.quantity.reindex(per_sale.index).astype(float) - disp.reindex(per_sale.index).fillna(0)
    assert (per_sale <= avail + 1e-6).all(), "a tape sale was used beyond its quantity"
    assert not set(f.sale_id) & {k for k, v in res["displaced"].items() if v >= s.quantity.get(k, 0)}, \
        "a fully displaced sale filled us"
    # 3b. queue consumed + our fills <= what the sale had left (the queue is not fed by items we sold)
    used = pd.Series(res["used"], dtype=float)
    avail_u = s.quantity.reindex(used.index).astype(float) - disp.reindex(used.index).fillna(0)
    assert (used <= avail_u + 1e-6).all(), "queue + our fills exceed a tape sale's quantity"
    # 4. fills only from sales of the lot's key; same channel under C2_chan, any channel otherwise
    assert (s.loc[f.sale_id, "key"].values == f.key.values).all()
    if cfg["fill"].endswith("_chan"):
        assert (ff.sale_ch.values == ff.lot_ch.values).all()
    other_ch = int((ff.sale_ch.values != ff.lot_ch.values).sum())
    # 5. buy decisions inside the window, thresholds, the planned ask, the K rule; no look-ahead in the fit cutoffs
    assert ((b.t >= cfg["buy_start"] - 1e-9) & (b.t <= cfg["buy_end"] + 1e-9)).all()
    assert cfg["buy_start"] >= res["key_start"] - 1e-9, "buy_start before key_start"
    assert res["fair_cutoff"] is None or res["fair_cutoff"] <= cfg["buy_start"] + 1e-9, "fair fitted after buy_start"
    assert res["fill_table"] is None or res["fill_table"]["cutoff"] <= cfg["buy_start"] + 1e-9, "fill table look-ahead"
    assert (b.price_each <= b.threshold + 1e-9).all()
    assert ((1 - cfg["fee"]) * b.planned_ask > b.price_each).all()
    assert (b.n_sales >= cfg["K"]).all()
    # 6. v2 key and universe: item_id keys, no rechargeables, no Pet; every group has a defined name
    it = res["items"]
    assert (it.key == it.item_id.astype(str)).all() and not it.key.str.contains("|", regex=False).any()
    assert set(it.group) <= set(GROUPS)
    assert not ((it.item_id // 10000).isin([207, 233])).any() and not (it.category == "Pet").any()
    # 7. buy rules: the next best other offer (next_best) / the depth quote (volume_depth) after each sweep > fair
    if cfg["buy_rule"] == "next_best":
        assert (b.next_best > b.fair).all(), "a buy with another offer at or below fair left"
    if cfg["buy_rule"] == "volume_depth":
        assert (b.qstar > b.fair).all(), "a buy with the depth quote at or below fair"
        pl = np.minimum(b.fair * 10 ** (cfg["b"] * b.sigma), np.where(np.isfinite(b.qstar), b.qstar - 1, np.inf))
        assert (b.planned_ask == np.ceil(pl - 1e-9)).all(), "planned ask is not min(fair*10^(b sigma), Q* - 1)"
    # 8. A_rank: each fill's share is p(k) of its epoch's k (the table's bin), times fill_scale
    if cfg["fill"] == "A_rank":
        t_ = res["fill_table"]
        pk = np.array([engine.p_of_k(t_, k) for k in f.k_cheaper.values]) * cfg["fill_scale"]
        assert np.allclose(pk, f.p_fill.values), "a fill's p_fill is not p(k)"
    return dict(buys=len(b), fills=len(f), sales_used=int(per_sale.size), displaced_sales=len(res["displaced"]),
                fills_from_another_channel=other_ch)


def check_price_priority(res):
    """Review 1.5, re-checked from the outputs of a run without a queue (A rules, record=True): replaying each key's
    fills in processing order, no fill went to a lot whose ask was above another lot of the key that was listed,
    priced at or below the sale, and still held units after that sale. Returns the number of sales checked."""
    cfg = res["cfg"]
    assert cfg["fill"].startswith("A_") and cfg["record"] and cfg["fill_priority"] == "ask"
    b, f, e = res["buys"], res["fills"], res["epochs"]
    if not len(f):
        return 0
    units = b.set_index("lot_id").units.to_dict()
    t_list = (b.set_index("lot_id").t + max(cfg["delay_min"] / 1440, cfg["list_min_s"] / 86400)).to_dict()
    starts = {l: (g.start.values, g.ask.values, g.p_fill.fillna(cfg["fill_scale"]).values)
              for l, g in e.sort_values(["lot_id", "epoch"]).groupby("lot_id")}
    n = 0
    for key, fk in f.groupby("key", sort=False):            # fills are in processing order within a key
        lots = b[b.key == key].lot_id.tolist()
        sold = dict.fromkeys(lots, 0.0)
        for sid, fs in fk.groupby("sale_id", sort=False):
            for r in fs.itertuples():
                sold[r.lot_id] += r.units
            tau = fs.sale_mid.iloc[0] if cfg["timing"] == "mid" else fs.sale_sold_after.iloc[0]
            pe, top = fs.sale_pe.iloc[0], fs.ask.max()
            for l in lots:
                if l in set(fs.lot_id) or l not in starts or t_list[l] > tau + 1e-9:
                    continue
                st, ak, pf = starts[l]
                j = int(np.searchsorted(st, tau + 1e-9, side="right")) - 1
                if j < 0 or ak[j] > pe + 1e-9 or pf[j] <= 0:
                    continue
                if units[l] - sold[l] > 1e-6:
                    assert ak[j] >= top - 1e-9, (key, sid, l, ak[j], top)   # a cheaper open lot was passed over
            n += 1
    return n


def check_displaced(res, data):
    """Re-check the engine's indexed displaced-sales logic against quote_book.displaced_sales (the original)."""
    sys.path.insert(0, f"{engine.DD}/quotes")
    import quote_book
    ev = data["ev"]
    sl = data["sales"].rename(columns={"id": "sale_id"})[["sale_id", "quote_id", "t_seen", "quantity"]]
    lifts = list(zip(res["buys"].quote_id, res["buys"].t, res["buys"].units, res["buys"].qty_items_listed))
    ref = quote_book.displaced_sales(sl, ev, lifts)
    mine = {int(k): v for k, v in res["displaced"].items()}
    ref = {int(k): float(v) for k, v in ref.items()}
    assert mine == ref, f"displaced sales differ: {len(mine)} vs {len(ref)}"
    return len(ref), sum(ref.values())


def check_market_book(res, data):
    """Recompute from the raw quote frame (not the engine's arrays), for every epoch: market_min (lowest other
    offer market-wide, our lifts before that instant excluded), queue ahead at <= our ask, and the ask rule
    ask = ceil(max(floor, min(fair * 10^(b sigma), market_min - 1))); for every buy: market_min and next_best
    (the book plus this scan's other rows of the key, minus the rows bought at that instant)."""
    cfg = res["cfg"]
    assert cfg["ask_scope"] == "auto" and not cfg["fill"].endswith("_chan") and cfg["fair"] != "literal"
    assert cfg["data_lag_min"] == 0 and cfg["valid_until"] == "hard" and cfg["ask_cap"]
    ev = data["ev"]
    bu = ev[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder]
    sa = data["sales"][data["sales"].universe.notna()]
    b, e = res["buys"], res["epochs"]
    depth = cfg["buy_rule"] == "volume_depth"
    n_ep = n_buy = 0

    def vol(st, sq, t):
        """V from the raw sales: all kinds, recorded quantities, seen_at < t; trailing 24 h / 2, or the units
        since the first sale scaled to 12 h over max(span, 6 h)."""
        k = st < t
        if not k.any():
            return 0.0
        span = t - st[k].min()
        if span >= 1.0:
            return cfg["vol_frac"] * sq[k & (st >= t - 1.0)].sum() / 2.0
        return cfg["vol_frac"] * sq[k].sum() * 0.5 / max(span, cfg["vol_min_cover_h"] / 24)

    def qdepth(pes, items, V):
        """Q* by brute force: walk the offers cheapest first; the first whose cumulative items exceed V."""
        cum = 0.0
        for p_, n_ in sorted(zip(pes, items), key=lambda z: z[0]):
            cum += n_
            if cum > V + 1e-9:
                return float(p_)
        return math.inf
    for key, eb in b.groupby("key"):
        sk = sa[sa.key == key]
        st, sq = sk.t_seen.values.astype(float), sk.quantity.values.astype(float)
        q = bu[bu.key == key]
        qt, qpe, qit = q.t.values, q.price_each.values, q.qty_items.values
        qvu = np.where(q.valid_until_hard.isna(), np.inf, q.valid_until_hard.values)
        qlin, qlid = q.lineage_id.values, q.listing_id.values
        bt, blin = eb.t.values, eb.lineage_id.values

        def book(t):
            lifted = set(blin[bt < t])
            m = (qt < t) & (qvu > t) & (qt >= t - cfg["book_age_h"] / 24)
            return m & ~np.isin(qlin, list(lifted))
        for _, r in e[e.key == key].iterrows():
            m = book(r.start)
            mm = float(qpe[m].min()) if m.any() else None
            assert (mm is None and (r.scope_min is None or r.scope_min != r.scope_min)) or abs(mm - r.scope_min) < 1e-9
            qa = float(qit[m & (qpe <= r.ask + engine.EPS)].sum())
            assert abs(qa - r.q_ahead) < 1e-6, (key, r.start, qa, r.q_ahead)
            kc = int((m & (qpe < r.ask - engine.EPS)).sum())     # A_rank's k: cheaper live offers market-wide
            assert kc == r.k_cheaper, (key, r.start, kc, r.k_cheaper)
            V = vol(st, sq, r.start)
            assert abs(V - r.V) < 1e-9 * max(1.0, V), (key, r.start, V, r.V)
            qs = qdepth(qpe[m], qit[m], V)
            assert qs == r.qstar or abs(qs - r.qstar) < 1e-9, (key, r.start, qs, r.qstar)
            cap = (qs if math.isfinite(qs) else None) if depth else mm
            tgt = r.fair * 10 ** (cfg["b"] * r.sigma)
            if cap is not None:
                tgt = min(tgt, cap - 1)
            if cfg.get("sell_loc") is not None:          # (the live store's price, no market cap, floor 0)
                tgt = engine.target_ask({"fair": r.fair}, cfg, None)
            assert r.ask == float(math.ceil(max(r.floor, tgt) - 1e-9)), (key, r.start)
            n_ep += 1
        for _, r in eb.iterrows():
            m = book(r.t)
            if cfg["scan_dedup"]:          # review ENG-10: a lineage read in this scan is not also in the as-of book
                m &= ~np.isin(qlin, list(set(qlin[qt == r.t])))
            bought_now = set(blin[bt == r.t])
            mm = float(qpe[m].min()) if m.any() else None
            assert (mm is None and (r.scope_min is None or r.scope_min != r.scope_min)) or abs(mm - r.scope_min) < 1e-9
            scan = (qt == r.t) & ~np.isin(qlin, list(set(blin[bt < r.t]) | bought_now))
            other = np.r_[qpe[m & ~np.isin(qlin, list(bought_now))], qpe[scan]]
            nb = float(other.min()) if len(other) else math.inf
            assert nb == r.next_best or abs(nb - r.next_best) < 1e-9, (key, r.t, nb, r.next_best)
            V = vol(st, sq, r.t)
            assert abs(V - r.V) < 1e-9 * max(1.0, V), (key, r.t, V, r.V)
            mb = m & ~np.isin(qlin, list(bought_now))
            qs = qdepth(np.r_[qpe[mb], qpe[scan]], np.r_[qit[mb], qit[scan]], V)
            assert qs == r.qstar or abs(qs - r.qstar) < 1e-9, (key, r.t, qs, r.qstar)
            n_buy += 1
    return n_ep, n_buy


def check_fair(res, data, n_trunc=12):
    """A fair object: every buy's fair equals a fresh predict(key, [scan instant]) and every epoch's fair a fresh
    predict(key, [epoch start]); causality: for a sample of those instants, a copy of the model prepared on the
    events truncated at t (only what was known strictly before t) gives the same value."""
    cfg = res["cfg"]
    if cfg["fair"] in engine.FAIR_BUILTIN:
        return "built-in fair (hand-checked in the spot checks)"
    m = engine.fair_model(cfg["fair"], cfg["fair_t_fit"])
    cut = engine.fair_cutoff(cfg["fair"], cfg["fair_t_fit"])
    pts = [(r.key, r.t, r.fair, r.sigma, r.fair_src) for r in res["buys"].itertuples()]
    pts += [(r.key, r.start, r.fair, r.sigma, r.fair_src) for r in res["epochs"].itertuples()]
    n = 0
    for k, t, fr, sg, src in pts:
        if src != cfg["fair"]:
            continue
        fl, sl = m.predict(k, np.array([t]))
        assert abs(10 ** fl[0] - fr) <= 1e-9 * fr and abs(sl[0] - sg) < 1e-12, (k, t)
        n += 1
    # the buy-check records sit at the scan instants of the buys
    hf = res["fair"]
    bc = hf[hf.purpose == "buy_check"].set_index(["key", "t"]).fair
    bb = res["buys"].set_index(["key", "t"]).fair
    bb = bb[~bb.index.duplicated()]
    assert np.allclose(bc.reindex(bb.index).values, bb.values), "buy fair differs from its buy_check record"
    # causality by truncation (review 1.6): a copy REFITTED on the events known before min(t, the fit cutoff) and
    # prepared on those known before t gives the same value; a fit that used data after t cannot pass
    pick = [p for p in pts if p[4] == cfg["fair"]]
    pick = pick[:: max(1, len(pick) // n_trunc)][:n_trunc]
    worst, refits = 0.0, {}
    can_refit = callable(getattr(m, "fit", None)) and isinstance(getattr(m, "p", None), dict)
    for k, t, fr, sg, _ in pick:
        if can_refit:
            tc = min(t, cut)
            if tc not in refits:
                mt = type(m)(**m.p)
                mt.fit(m.events.truncate(tc), tc)
                refits[tc] = mt
            mt = copy.copy(refits[tc])
        else:
            mt = copy.copy(m)
        mt.prepare(m.events.truncate(t))
        fl, sl = mt.predict(k, np.array([t]))
        d = max(abs(fl[0] - math.log10(fr)), abs(sl[0] - sg))
        worst = max(worst, d)
        assert d < 1e-9, f"fair object not causal at {k} {t}: {fl[0]} vs {math.log10(fr)}"
    return f"{n} buy/epoch fair values equal a fresh predict at that instant; fit cutoff {cut:.6f} <= buy_start " \
           f"{cfg['buy_start']:.6f}; truncation test on {len(pick)} instants, " \
           f"{'refitted on the data before min(t, cutoff)' if can_refit else 'constants kept (no fit method)'}: " \
           f"max |difference| {worst:.1e}"


def spot_check(res, key, data):
    cfg = res["cfg"]
    b = res["buys"][res["buys"].key == key]
    f = res["fills"][res["fills"].key == key]
    e = res["epochs"][res["epochs"].key == key] if len(res["epochs"]) else pd.DataFrame()
    it = res["items"].set_index("key").loc[key]
    log(f"\n--- spot check {key} ({it['name']}, {it.group}) ---")
    log(f"  buys {int(it.buys)}, units {it.units_bought:.0f}, sold {it.units_sold:.0f}, realized {it.realized:,.0f}, "
        f"leftover cost {it.leftover_cost:,.0f} mark {it.leftover_mark:,.0f}, net {it.net:,.0f}; "
        f"fair_end {it.fair_end:.2f} sigma_end {it.sigma_end:.3f}")
    for _, r in b.head(8).iterrows():
        log(f"  BUY  {r.lot_id:>14} h{(r.t - T_START) * 24:5.2f} ch{r.ch:>2} rm{r.room:>2} {r.units:>5} x "
            f"{r.price_each:9.2f} (fair {r.fair:9.2f} [{r.fair_src}], sigma {r.sigma:.3f}, thr {r.threshold:9.2f}, "
            f"next best {r.next_best:9.2f}, market_min {r.scope_min if r.scope_min is not None else float('nan'):9.2f}, "
            f"planned ask {r.planned_ask:8.0f}, floor {r.floor:8.2f}) n_sales {r.n_sales}")
    for _, r in f.head(10).iterrows():
        log(f"  FILL {r.lot_id:>14} ep{r.epoch} sale {r.sale_id} ({r.sale_kind}, ch{r.sale_ch} rm{r.sale_room}, "
            f"{r.sale_pe:.2f}/item, mid h{(r.sale_mid - T_START) * 24:5.2f}, seen h{(r.t_credit - T_START) * 24:5.2f}) "
            f"-> {r.units:g} @ ask {r.ask:.0f}, cost {r.cost:.2f} each, pnl {r.pnl:,.1f}")
    for _, r in e.head(8).iterrows():
        log(f"  EPOCH {r.lot_id:>14} ep{r.epoch} h{(r.start - T_START) * 24:5.2f} fair {r.fair:9.2f} "
            f"market_min {r.scope_min if r.scope_min == r.scope_min and r.scope_min is not None else float('nan'):9.2f} "
            f"target {r.target:9.2f} ask {r.ask:8.0f} floor {r.floor:8.2f} queue ahead {r.q_ahead:g} "
            f"(left {r.q_ahead_left:g}) units left {r.remaining_at_start:g}")
    # hand re-computation of the first buy's fair price, straight from the frames
    if len(b) and cfg["fair"] == "blend":
        r = b.iloc[0]
        s = data["sales"]
        h = s[(s.key == key) & (s.t_seen < r.t) & ~s.fat_finger & s.universe.notna()].sort_values(["t_seen", "id"])
        lp = np.log10(h.price_each.values)
        S = np.median(lp[-20:])
        med = np.median(lp)
        k = lp[np.abs(lp - med) <= np.log10(3)]
        sig = max(k.std(ddof=1) if len(k) >= 2 else 0.03, 0.03) * np.sqrt(1 + 1 / len(lp))
        ev = data["ev"]
        vu = ev.valid_until_hard if cfg["valid_until"] == "hard" else ev.valid_until
        lifted = set(res["buys"][(res["buys"].key == key) & (res["buys"].t < r.t)].lineage_id)
        bk = ev[(ev.key == key) & (ev.t < r.t) & ~(vu <= r.t) & ((r.t - ev.t) * 24 <= 3)
                & (ev.liftable == 1) & ~ev.placeholder & ~ev.lineage_id.isin(lifted)]
        Q = np.quantile(np.log10(bk.price_each), 0.2) if len(bk) >= 3 else None
        fair = 10 ** (0.6 * S + 0.4 * Q) if Q is not None else 10 ** S
        log(f"  hand check of first buy (blend): n={len(lp)} S={10 ** S:.2f} Q={10 ** Q if Q is not None else None} "
            f"book={len(bk)} fair={fair:.2f} (engine {r.fair:.2f}), sigma={sig:.4f} (engine {r.sigma:.4f})")
        assert abs(fair - r.fair) < 1e-6 * fair and abs(sig - r.sigma) < 1e-9
    elif len(b) and cfg["fair"] not in engine.FAIR_BUILTIN:
        r = b.iloc[0]
        fl, sl = engine.fair_model(cfg["fair"]).predict(key, np.array([r.t]))
        log(f"  hand check of first buy ({cfg['fair']}): predict at the scan instant -> fair {10 ** fl[0]:.2f}, "
            f"sigma {sl[0]:.4f} (engine {r.fair:.2f}, {r.sigma:.4f})")


# ====================================================================================== sell-through (owner)
def sellthrough(res, bucket_h=2.0, horizons=(2, 4, 6)):
    """By 2-hour buy bucket (hours into the window) and group: lots and units bought, % of units sold by T_END,
    % sold within h hours of the buy (fill credit time t_credit = the sale's seen_at, minus the buy time), and the
    share of lots with any sale. A horizon is only counted for a bucket whose END + h fits inside the window
    (bucket_end_h + h <= 12); otherwise the value is empty and within_{h}h_fits = 0. The 'all' bucket row
    counts each horizon over the buckets where it fits."""
    b = res["buys"][["lot_id", "group", "t", "units", "cost"]].copy()
    f = res["fills"][["lot_id", "units", "t_credit"]].merge(b[["lot_id", "t"]], on="lot_id")
    f["dt_h"] = (f.t_credit - f.t) * 24
    b = b.set_index("lot_id")
    b["sold_end"] = f.groupby("lot_id").units.sum().reindex(b.index).fillna(0.0)
    for h in horizons:
        b[f"sold_{h}h"] = f[f.dt_h <= h + 1e-9].groupby("lot_id").units.sum().reindex(b.index).fillna(0.0)
    nb = int(round(WIN_H / bucket_h))
    b["bucket"] = np.minimum(np.floor((b.t - T_START) * 24 / bucket_h + 1e-9), nb - 1).astype(int)
    rows = []
    for g in ("all",) + GROUPS:
        x = b if g == "all" else b[b.group == g]
        for k in list(range(nb)) + ["all"]:
            y = x if k == "all" else x[x.bucket == k]
            lo, hi = (0.0, WIN_H) if k == "all" else (k * bucket_h, (k + 1) * bucket_h)
            u = y.units.sum()
            r = dict(group=g, buy_bucket=("all" if k == "all" else f"{lo:g}-{hi:g}h"), bucket_start_h=lo,
                     bucket_end_h=hi, lots=len(y), units_bought=u, cost_bought=y.cost.sum(),
                     units_sold_by_end=y.sold_end.sum(),
                     pct_units_sold_by_end=100 * y.sold_end.sum() / u if u else np.nan,
                     lots_any_sale=int((y.sold_end > 1e-9).sum()),
                     pct_lots_any_sale=100 * (y.sold_end > 1e-9).mean() if len(y) else np.nan)
            for h in horizons:
                if k == "all":
                    z = y[(y.bucket + 1) * bucket_h + h <= WIN_H + 1e-9]
                    fits = int(len(z) > 0)
                else:
                    z = y
                    fits = int(hi + h <= WIN_H + 1e-9)
                uz = z.units.sum()
                r[f"within_{h}h_fits"] = fits
                r[f"pct_units_sold_within_{h}h"] = 100 * z[f"sold_{h}h"].sum() / uz if (fits and uz) else np.nan
                r[f"units_basis_{h}h"] = uz if fits else np.nan
            rows.append(r)
    return pd.DataFrame(rows)


def time_to_sell(res, step_h=0.25):
    """Kaplan-Meier over units: a unit's time is (fill credit - buy) in hours if it sold, else it is censored at
    T_END - buy. S(t) = prod over sale times t_i <= t of (1 - sold_i / at_risk_i); pct_sold = 100 (1 - S).
    Evaluated on a step_h grid from 0 to 12 h, per group and 'all'."""
    b = res["buys"][["lot_id", "group", "t", "units"]]
    f = res["fills"][["lot_id", "units", "t_credit"]].merge(b[["lot_id", "t", "group"]], on="lot_id")
    ev_ = pd.DataFrame(dict(group=f.group, h=(f.t_credit - f.t) * 24, sold=f.units, cens=0.0))
    left = b.set_index("lot_id").units - f.groupby("lot_id").units.sum().reindex(b.lot_id).fillna(0.0).values
    cz = pd.DataFrame(dict(group=b.group.values, h=(T_END - b.t.values) * 24, sold=0.0, cens=left.values))
    allev = pd.concat([ev_, cz[cz.cens > 1e-9]], ignore_index=True)
    grid = np.round(np.arange(0, WIN_H + 1e-9, step_h), 4)
    rows = []
    for g in ("all",) + GROUPS:
        x = allev if g == "all" else allev[allev.group == g]
        if not len(x):
            continue
        tot = x.sold.sum() + x.cens.sum()
        agg = x.groupby("h")[["sold", "cens"]].sum().sort_index()
        at_risk = tot - (agg.sold + agg.cens).cumsum().shift(1, fill_value=0.0)   # events before (sales first)
        surv = (1 - agg.sold / at_risk.where(at_risk > 1e-12)).fillna(1.0).cumprod()
        for gh in grid:
            j = agg.index.searchsorted(gh, side="right") - 1
            S = float(surv.iloc[j]) if j >= 0 else 1.0
            done = agg.iloc[: j + 1] if j >= 0 else agg.iloc[:0]
            rows.append(dict(group=g, hours_since_buy=gh, km_pct_sold=100 * (1 - S),
                             at_risk_units=float(tot - done.sold.sum() - done.cens.sum()),
                             sold_units_cum=float(done.sold.sum()), censored_units_cum=float(done.cens.sum()),
                             units_total=float(tot)))
    return pd.DataFrame(rows)


# ====================================================================================== main
def main():
    global DATA
    serial = "--serial" in sys.argv
    os.makedirs(OUT, exist_ok=True)
    T0 = time.time()
    log(f"market-maker backtest run, {time.strftime('%Y-%m-%d %H:%M:%S')} (spec v2: owner decisions 2026-10-10); "
        f"window [{T_START:.6f}, {T_END:.6f}] julian days; default fair = {FAIR}; outputs -> {os.path.relpath(OUT, HERE)}")
    engine.DEFAULT["fair"] = FAIR                # the runs (and the forked pool) use this fair by default
    t = time.time()
    DATA = engine.load_data(use_cache="--no-cache" not in sys.argv)
    for line in DATA["log"]:
        log(" ", line)
    ks = DATA["keys"]
    s, ev = DATA["sales"], DATA["ev"]
    log(f"data loaded in {time.time() - t:.1f} s: {len(s):,} sales ({int(s.universe.notna().sum()):,} in the universe), "
        f"{len(ev):,} quote observations ({int(ev.universe.notna().sum()):,} universe, "
        f"{int(ev.placeholder.sum())} placeholders, {int((ev.liftable == 0).sum())} not liftable)")
    log(f"keys (item_id) with a liftable universe quote in the window: {len(ks)} "
        + ", ".join(f"{g} {sum(k.universe == g for k in ks.values())}" for g in GROUPS))
    # ---- fair objects (loaded and warmed before the fork pool copies them)
    t = time.time()
    fairs = {}
    for name in [FAIR] + [n for n in ("v2", "v3") if n != FAIR]:
        if name in engine.FAIR_BUILTIN:
            continue
        ok, msg = try_fair(name)
        fairs[name] = ok
        log(f"  fair object {msg}")
    assert FAIR in engine.FAIR_BUILTIN or fairs.get(FAIR), f"the default fair {FAIR} is not usable"
    extra = []
    for name, ok in fairs.items():
        if ok and name != FAIR:
            extra += [dict(name=f"fair_{name}", fair=name),
                      dict(name=f"fair_{name}_fallback_blend", fair=name, fair_fallback="blend"),
                      dict(name=f"fair_{name}_next_best(b0.5)", fair=name, buy_rule="next_best", b=0.5),
                      dict(name=f"fair_{name}_threshold_only(b0.5)", fair=name, buy_rule="threshold_only", b=0.5)]
    log(f"  fair objects ready in {time.time() - t:.1f} s")
    # ---- the A_rank capture table (review 1.1): fitted on real listing intervals that END before T_START
    t = time.time()
    table = fill_check.fit_table(DATA, T_START)
    log(f"  A_rank capture table (fill_check.fit_table, cutoff T_START, {sum(table['n_intervals'])} single-unit "
        f"intervals): " + ", ".join(f"k {l} {p_:.3f} (n {n_})" for l, p_, n_ in
                                     zip(table["labels"], table["p"], table["n_intervals"]))
        + (f"; thin bins {table['thin_bins']}" if table["thin_bins"] else "") + f" ({time.time() - t:.1f} s)")
    for c_ in VARIANTS:
        if c_.get("fill") == "A_rank":
            c_.setdefault("fill_table", table)

    # ------------------------------------------------------------------ history files (section 1)
    t = time.time()
    su = s[s.universe.notna()]
    hs = pd.DataFrame(dict(
        key=su.key, key_v1=su.key_v1, item_id=su.item_id, item_name=su.item_name, category=su.category,
        group=su.universe, sale_id=su.id, kind=su.kind, t_known=su.t_seen, sold_after=su.t_after, seen_at=su.t_seen,
        sofs_bounded_t_lo=np.where(su.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')), su.t_lo, np.nan),
        sofs_t_lo_source=np.where(su.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')), su.t_lo_src, None),
        price_each=su.price_each, quantity=su.quantity, quantity_assumed=su.quantity_assumed,
        channel=su.channel, room=su.room, fat_finger=su.fat_finger.astype(int),
        in_fair=(~su.fat_finger).astype(int), in_tape_default=su.kind.isin(["sold", "partial"]).astype(int),
    )).sort_values(["key", "t_known", "sale_id"])
    hs.to_csv(os.path.join(OUT, "history_sales.csv.gz"), index=False)
    eu = ev[ev.universe.notna()]
    hq = pd.DataFrame(dict(
        key=eu.key, key_v1=eu.key_v1, item_id=eu.item_id.astype("Int64"), item_name=eu.item_name, group=eu.universe,
        t=eu.t, valid_until=eu.valid_until_hard, valid_until_quote_book=eu.valid_until, price_each=eu.price_each,
        price_bundle=eu.price_bundle, bundle_size=eu.bundle_size, quantity=eu.qty_items, qty_bundles=eu.qty_bundles,
        channel=eu.channel, room=eu.room, quote_id=eu.quote_id, lineage_id=eu.lineage_id, liftable=eu.liftable,
        placeholder=eu.placeholder.astype(int), in_book=((eu.liftable == 1) & ~eu.placeholder).astype(int),
        outcome_next_look=eu.outcome,
    )).sort_values(["key", "t", "quote_id"])
    hq.to_csv(os.path.join(OUT, "history_quotes.csv.gz"), index=False)
    log(f"history_sales {len(hs):,} rows, history_quotes {len(hq):,} rows ({time.time() - t:.1f} s)")

    # ------------------------------------------------------------------ default run
    t = time.time()
    res = engine.run(DATA, dict(name="default", record=True))
    log(f"\ndefault run: {res['seconds']:.1f} s; config: " + ", ".join(f"{k}={res['cfg'][k]}" for k in PARAM_COLS))
    inv = check_invariants(res, DATA)
    nd, nditems = check_displaced(res, DATA)
    log(f"  invariants ok: {inv}; displaced sales match quote_book.displaced_sales ({nd} sales, {nditems:g} items)")
    ne, nbu = check_market_book(res, DATA)
    log(f"  market-wide book recomputed from the raw quotes and sales: V, Q*, market_min, queue ahead and the ask rule "
        f"on {ne} epochs; V, Q*, market_min and next_best on {nbu} buys: all equal")
    log(f"  fair check: {check_fair(res, DATA)}")
    # ---- A_rank (review 1.1) and price priority (1.5): a recorded A_rank run, re-checked from its outputs
    ra = engine.run(DATA, dict(name="fill_A_rank", fill="A_rank", fill_table=table, record=True))
    inv_a = check_invariants(ra, DATA)
    npp = check_price_priority(ra)
    ka = ra["epochs"].k_cheaper
    log(f"  A_rank run: {inv_a['buys']} buys, {inv_a['fills']} fills, realized {ra['items'].realized.sum():,.0f}; "
        f"invariants ok; price priority re-checked on {npp} filled sales (no fill above a cheaper open lot); "
        f"epochs with k = 0: {100 * (ka == 0).mean():.1f}%, median k {ka.median():g}")
    # the generic share code path: a constant table equals A_any at that share, exactly
    r1 = engine.run(DATA, dict(fill="A_rank", fill_table=dict(table, p=[0.35] * len(table["p"]))))
    r2 = engine.run(DATA, dict(fill="A_any", fill_scale=0.35))
    c_ = ["key", "buys", "units_sold", "realized", "net", "fills"]
    assert r1["items"][c_].equals(r2["items"][c_]), "A_rank with a constant table differs from A_any"
    log(f"  A_rank with a constant table 0.35 == A_any x 0.35 exactly (realized {r1['items'].realized.sum():,.0f})")
    # refusals (no look-ahead, no silent zero-buy window)
    refused = []
    for what, c_ in (("fill table cutoff after buy_start", dict(fill="A_rank", fill_table=dict(table, cutoff=T_START + 0.01))),
                     ("buy_start before key_start", dict(buy_start=T_START - 0.1)),
                     ("buy_end after horizon_end", dict(horizon_end=T_END - 0.1)),
                     ("fill table not usable (fill_check could not fit it)",
                      dict(fill="A_rank", fill_table=dict(table, valid=False, reason="test: no full-coverage hours"))),
                     ("fill table from another snapshot file",
                      dict(fill="A_rank", fill_table=dict(table, fingerprint=dict(table["fingerprint"],
                                                                                   realpath="/elsewhere/x.db")))),
                     ("fill table without the coverage / censoring rules", dict(fill="A_rank",
                                                                                  fill_table=dict(table, fit_version=1))),
                     ("a run reaching a thin k bin", dict(fill="A_rank", fill_table=dict(
                         table, n_intervals=[0] * len(table["n_intervals"]))))):
        try:
            engine.run(DATA, c_)
        except ValueError:
            refused.append(what)
    assert len(refused) == 7, refused
    log(f"  refused as it should: {'; '.join(refused)}")
    items = res["items"].copy()
    items.insert(0, "run", "default")
    items = items.sort_values(["group", "net"], ascending=[True, False])
    items.round(4).to_csv(os.path.join(OUT, "items_default.csv"), index=False)
    # cost = mesos paid for the row's units (buy: the lot; fill: the units sold, at cost); cost_each = per item
    b = res["buys"].assign(event="buy", hours_into_window=lambda x: (x.t - T_START) * 24,
                           cost_each=lambda x: x.price_each)
    f = res["fills"].rename(columns={"cost": "cost_each"}).assign(
        event="fill", t=lambda x: x.t_credit, hours_into_window=lambda x: (x.t_credit - T_START) * 24,
        cost=lambda x: x.units * x.cost_each)
    trades = pd.concat([b, f], ignore_index=True, sort=False)
    first = ["event", "group", "key", "name", "lot_id", "t", "hours_into_window", "ch", "room", "units",
             "price_each", "cost", "cost_each", "ask", "proceeds", "pnl", "lot_pnl", "fair", "fair_src", "sigma",
             "threshold", "V", "vol12h_avg", "qstar", "next_best", "sweep_rows", "planned_ask", "ask_scope", "scope_min", "floor", "snipe",
             "n_sales", "n_book", "bundle_size", "bundles", "price_bundle", "qty_items_listed", "quote_id",
             "lineage_id", "scan_id", "epoch", "sale_id", "sale_kind", "sale_ch", "sale_room", "sale_pe",
             "sale_sold_after", "sale_mid", "t_credit"]
    trades = trades[[c for c in first if c in trades.columns]].sort_values(["t", "event", "lot_id"])
    trades = trades.rename(columns={"scope_min": "market_min"})
    # flag (not filter) buys of (item, bundle size) pairs the quotes lens found unit-ambiguous: the bundle price
    # is about the single-item price, so "N for X" may really mean X each
    ua = pd.read_csv(f"{engine.DD}/quotes/unit_ambiguous_items.csv", dtype={"item_key": str})
    ua = set(zip(ua.item_key.str.split("|").str[0], ua.bundle))
    trades["unit_ambiguous_bundle"] = [int(e == "buy" and (str(k), bs) in ua)
                                       for e, k, bs in zip(trades.event, trades.key, trades.bundle_size)]
    amb = trades[trades.unit_ambiguous_bundle == 1]
    log(f"  buys of unit-ambiguous (item, bundle) pairs: {len(amb)} ({', '.join(sorted(set(amb.name)))}); "
        f"their lot P&L {amb.lot_pnl.sum():,.0f}")
    trades.to_csv(os.path.join(OUT, "trades_default.csv"), index=False)
    res["epochs"].rename(columns={"scope_min": "market_min"}).to_csv(os.path.join(OUT, "epochs_default.csv"),
                                                                     index=False)
    hf = res["fair"].sort_values(["key", "t", "purpose"])
    hf.to_csv(os.path.join(OUT, "history_fair.csv.gz"), index=False)
    log(f"  items_default {len(items)} rows, trades_default {len(trades)} rows ({len(b)} buys, {len(f)} fills), "
        f"epochs {len(res['epochs'])}, history_fair {len(hf):,} rows ({time.time() - t:.1f} s incl. writing)")
    tot = pd.DataFrame(engine.totals(res)).set_index("group").T
    log("\ndefault totals (headline = 'all'):\n" + tot.to_string())
    log(f"\nbuy rule (default {res['cfg']['buy_rule']}, vol_frac {res['cfg']['vol_frac']}, a {res['cfg']['a']}, "
        f"b {res['cfg']['b']}): quotes passing the price threshold {int(tot.loc['thr_pass', 'all'])}; rejected because "
        f"the depth quote Q* <= fair: {int(tot.loc['depth_rejected', 'all'])} (at "
        f"{int(tot.loc['depth_rejected_instants', 'all'])} scan instants); rejected by the planned-ask test "
        f"(0.97 x min(fair 10^(b sigma), Q* - 1) <= price): {int(tot.loc['planned_fail', 'all'])}; bought "
        f"{int(tot.loc['buys', 'all'])}. By group: " + "; ".join(
            f"{g} {int(tot.loc['thr_pass', g])} pass / {int(tot.loc['depth_rejected', g])} depth / "
            f"{int(tot.loc['planned_fail', g])} planned / {int(tot.loc['buys', g])} bought" for g in GROUPS))
    log("buy rule counters (next_best rule only; 0 under volume_depth): quotes passing the price threshold (1) "
        f"{int(tot.loc['thr_pass', 'all'])}; the next-best rule (2) rejected {int(tot.loc['nb_rejected', 'all'])} of them "
        f"(at {int(tot.loc['nb_rejected_instants', 'all'])} scan instants); of the rest, the planned-ask test rejected "
        f"{int(tot.loc['planned_fail', 'all'])} (and {int(tot.loc['planned_sweep_rejected', 'all'])} rows of the same "
        f"sweeps, which would have left that row at or below fair); bought {int(tot.loc['buys', 'all'])}; "
        f"scan instants where the fair object could not price the key: {int(tot.loc['unpriced_checks', 'all'])} "
        f"({int(tot.loc['keys_unpriced', 'all'])} keys, by group: "
        + ", ".join(f"{g} {int(tot.loc['keys_unpriced', g])}" for g in GROUPS) + ")")
    # ---- sell-through by buy time and hours held (owner)
    st = sellthrough(res)
    st.round(3).to_csv(os.path.join(OUT, "sellthrough_default.csv"), index=False)
    ttS = time_to_sell(res)
    ttS.round(4).to_csv(os.path.join(OUT, "time_to_sell_default.csv"), index=False)
    c = ["group", "buy_bucket", "lots", "units_bought", "pct_units_sold_by_end", "pct_units_sold_within_2h",
         "pct_units_sold_within_4h", "pct_units_sold_within_6h", "pct_lots_any_sale"]
    log("\nsell-through by 2 h buy bucket (empty: that horizon does not fit inside the window):\n"
        + st[st.lots > 0][c].round(1).to_string(index=False))
    pv = ttS[ttS.hours_since_buy.isin([1, 2, 4, 6, 8, 10, 12])].pivot(index="hours_since_buy", columns="group",
                                                                         values="km_pct_sold")
    log("\ntime to sell (Kaplan-Meier over units, censored at T_END): % of units sold by hours since the buy\n"
        + pv.round(1).to_string())
    # the same sell-through table for the earlier buy rules (comparison; one file, column `run`)
    sts = [st.assign(run="default")]
    kms = [ttS.assign(run="default")]
    for c_ in (dict(name="buy_next_best(b0.5)", buy_rule="next_best", b=0.5),
               dict(name="buy_threshold_only(b0.5)", buy_rule="threshold_only", b=0.5)):
        r_ = engine.run(DATA, c_)
        sts.append(sellthrough(r_).assign(run=c_["name"]))
        kms.append(time_to_sell(r_).assign(run=c_["name"]))
    sb = pd.concat(sts, ignore_index=True)
    sb = sb[["run"] + [c for c in sb.columns if c != "run"]]
    sb.round(3).to_csv(os.path.join(OUT, "sellthrough_by_rule.csv"), index=False)
    kb = pd.concat(kms, ignore_index=True)
    kb = kb[["run"] + [c for c in kb.columns if c != "run"]]
    kb.round(4).to_csv(os.path.join(OUT, "time_to_sell_by_rule.csv"), index=False)
    x_ = sb[(sb.group == "all")]
    log("\nsell-through by buy rule ('all' groups): % of units sold by end / within 2, 4, 6 h of the buy\n"
        + x_[["run", "buy_bucket", "lots", "units_bought", "pct_units_sold_by_end", "pct_units_sold_within_2h",
              "pct_units_sold_within_4h", "pct_units_sold_within_6h", "pct_lots_any_sale"]].round(1).to_string(index=False))
    pk = kb[(kb.group == "all") & kb.hours_since_buy.isin([2, 4, 6, 12])].pivot(index="hours_since_buy", columns="run",
                                                                              values="km_pct_sold")
    log("\ntime to sell by buy rule (Kaplan-Meier, 'all'): % of units sold by hours since the buy\n" + pk.round(1).to_string())
    # fills by hour of the window (censoring is visible here)
    fh = f.assign(h=lambda x: (x.hours_into_window // 1).astype(int)).groupby("h").agg(
        fills=("units", "size"), units=("units", "sum"), pnl=("pnl", "sum")).round(0)
    bh = b.assign(h=lambda x: (x.hours_into_window // 1).astype(int)).groupby("h").agg(
        buys=("units", "size"), cost=("cost", "sum")).round(0)
    log("\nbuys and fills by hour into the window (all groups):\n" + bh.join(fh, how="outer").fillna(0).to_string())
    # top / bottom items
    c = ["key", "name", "group", "buys", "units_bought", "units_sold", "realized", "leftover_cost",
         "leftover_mark", "net", "net_mark_qall", "net_mark_S", "net_ex_largest_trade", "tape_sales_filled"]
    log("\ntop 15 items by net (default):\n" + items.sort_values("net", ascending=False)[c].head(15).round(0).to_string(index=False))
    log("\nbottom 5 items by net (default):\n" + items.sort_values("net")[c].head(5).round(0).to_string(index=False))
    # our own lifts drain the cheap side of the T_END book: v1 blend mark with them out minus with them in
    si = items.assign(self_impact=lambda x: x.net_mark_blend - x.net_mark_qall)
    log("\nlargest self-impact on the v1 blend end mark (blend mark with our lifted quotes out of the T_END book minus "
        "with them in; the default fair object always sees them):\n"
        + si.sort_values("self_impact", ascending=False)[["key", "name", "group", "leftover_units", "tape_vol_12h",
                                                          "mark_per_unit_end", "mark_per_unit_qall", "net",
                                                          "net_mark_qall", "self_impact"]].head(10).round(1).to_string(index=False))
    # spot checks: the busiest key, a scroll, an equipment item
    traded = items[items.buys > 0]
    picks = []
    if len(traded):
        picks.append(traded.sort_values(["tape_sales_filled", "key"]).key.iloc[-1])
    for g, cat in (("Use", None), ("Equip", None), ("Cash/NX", None)):
        sc = traded[(traded.group == g) & (traded.fills > 0) & ~traded.key.isin(picks)]
        if len(sc):
            picks.append(sc.sort_values(["net", "key"]).key.iloc[-1])
    for k in picks:
        spot_check(res, k, DATA)

    # ------------------------------------------------------------------ grid and variants
    t = time.time()
    g = pd.DataFrame(run_many(GRID, serial))
    g.to_csv(os.path.join(OUT, "grid.csv"), index=False)
    log(f"\ngrid: {len(GRID)} runs in {time.time() - t:.1f} s (default rules: fair {FAIR}, buy rule volume_depth, vol_frac 0.10, C2_any)")
    for u in ("all",) + GROUPS:
        x = g[g.group == u]
        if not x.buys.sum():
            continue
        log(f"  {u}: net (realized) [buys] by a (rows) x b (columns)")
        p = x.pivot(index="a", columns="b", values="net").round(0)
        r = x.pivot(index="a", columns="b", values="realized").round(0)
        n = x.pivot(index="a", columns="b", values="buys")
        log((p.astype(int).astype(str) + " (" + r.astype(int).astype(str) + ") [" + n.astype(str) + "]").to_string())
    t = time.time()
    v = pd.DataFrame(run_many(VARIANTS + extra, serial))
    v.to_csv(os.path.join(OUT, "variants.csv"), index=False)
    log(f"\nvariants: {len(VARIANTS + extra)} runs in {time.time() - t:.1f} s")
    cols = ["run", "items_traded", "buys", "units_bought", "units_sold", "sell_through", "realized", "leftover_cost",
            "net", "net_ex_snipes", "peak_capital_at_once", "thr_pass", "depth_rejected", "nb_rejected",
            "planned_fail"]
    log("headline ('all' groups):\n" + v[v.group == "all"][cols].round(2).to_string(index=False))
    log("\nrealized by group:\n" + v.pivot(index="run", columns="group", values="realized")
        .reindex(columns=["all"] + list(GROUPS)).reindex([c["name"] for c in VARIANTS + extra]).round(0).to_string())
    cols = ["run", "realized", "realized_ex_largest_fill", "largest_fill_pnl", "largest_fill_key", "net",
            "net_mark_qall", "net_mark_S", "net_mark_le_cost", "net_liq_capped", "net_mark_blend"]
    log("\nvariants ('all'): mark alternatives and the largest single fill\n"
        + v[v.group == "all"][cols].round(0).to_string(index=False))
    # the default totals must be identical whichever path ran them (determinism)
    d1 = v[v.run == "default"].set_index("group")[["realized", "net", "buys"]]
    d2 = tot.T[["realized", "net", "buys"]].astype(float)
    assert np.allclose(d1.values.astype(float), d2.loc[d1.index].values), "default run not reproducible"
    log("  determinism: the default run repeated in the variants pool gives identical totals")
    log(f"\ntotal wall time {time.time() - T0:.1f} s")
    with open(os.path.join(OUT, "run_log.txt"), "w") as fh:
        fh.write(LOG.getvalue())


if __name__ == "__main__":
    main()
