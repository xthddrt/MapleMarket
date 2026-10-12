"""Web data for the website's Scalp tab (review/scalp.html, served by review_server.py at /scalp): every item
under the store-scalping strategy (research/optimize/strategy.py), on the most recent snapshot, in two rolling
windows, each its own engine run.

    <repo>/.venv/bin/python <repo>/research/optimize/export_scalp.py
        [--out central/scalp_web] [--context-h 24] [--step-min 10] [--swap dir|link] [--allow-fair-drift]
(research/optimize/refresh_scalp.py runs it after freezing a new snapshot and rebuilding the caches and the fill
tables; on the server with --swap link. --out defaults to MM_WORK/scalp_web when MM_WORK is set.)

Windows (strategy.WINDOWS, relative to the snapshot's last scan T): previous 12 h = [T - 1.0, T - 0.5), recent 12 h
= [T - 0.5, T]. Each window is a SEPARATE engine run per b (code review 1.3): buys in the window; sales, reprices and
the end mark up to the window's own end (horizon_end); fair_v3 fitted on data strictly before the window's start
(fair_t_fit, review 1.6); fill A_rank with the capture table fitted on listing intervals that ended before the
window's start (prev: fill_table_T-24h.json, recent: fill_table_T-12h.json; review 1.1). The optimistic case runs the
same windows with every p(k) at the upper end of its 90% interval (strategy.OPT_Z).
J (the score, labelled NET on the page; owner, 2026-10-11) per item and window = the engine's net (checked lot by lot
here; was its net_mark_le_cost). Store slots and the store: strategy.candidates / store_fcfs. Pass rule (owner):
NET > 0 in BOTH windows and total NET >= 10,000; passing items are ranked by NET per slot-hour over both windows.
Store numbers (review 1.2):
  out of sample (the headline): the item list is chosen on the previous 12 h only (items with J > 0 there, ranked by
      their J per slot-hour there); the 18-slot store then runs, first come first served, on the recent 12 h's
      candidates of the top 18 / 25 / 40 items of that list;
  hindsight (in sample, labelled so): the passing list (it uses the recent window too) and the store over both
      windows' candidates.
Market numbers count every sale seen in [T - 1.0, T]; the market edge is the exact best matching of those sales
(export_web.round_trips), against the chart's fair just before each (each window's own fair_v3 object).

Writes (no seller names) to a temporary folder; every check runs on it (J per lot against the engine, candidates
against J, the chart's fair line against the values each run recorded, every item file stamped with this export's
generated_ms) and only then is it swapped in for --out (export_web.publish): a failed check leaves --out as it was.
items.json {"meta", "items"} and item/<key>.json (the Backtest tab's series format, export_web.item_series; lot ids
<key>#P<n> for the previous window's run, <key>#R<n> for the recent one's). --swap dir (default): the old folder is
renamed away and the new one renamed in (deploy/push_backtest.py copies a real folder). --swap link (the server): the
new folder becomes <out>.v<time> next to --out and the symlink --out is switched to it in one rename (atomic).
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backtest"))
import engine  # noqa: E402  (puts research/ on sys.path: mm_paths)
import mm_paths  # noqa: E402
import export_web as W  # noqa: E402
import strategy as ST  # noqa: E402

REPO = mm_paths.REPO
OUT = os.path.join(mm_paths.WORK, "scalp_web") if mm_paths.WORK else os.path.join(REPO, "central", "scalp_web")
LOT_TAG = {"prev": "P", "recent": "R"}
BUY_COLS = ["key", "lot_id", "t", "units", "price_each", "copy_factor", "fair", "sigma", "threshold", "next_best",
            "planned_ask", "floor", "ch", "lot_pnl", "listing_id"]
FILL_COLS = ["key", "lot_id", "t_credit", "units", "pnl", "ask", "sale_id", "sale_kind", "sale_sold_after",
             "k_cheaper", "p_fill"]
EPOCH_COLS = ["key", "lot_id", "start", "ask", "k_cheaper", "p_fill"]
FAIR_COLS = ["key", "t", "fair", "sigma_log10", "fair_src"]
ITEM_COLS = ["key", "name", "group", "buys", "units_bought", "units_sold", "realized", "net_mark_le_cost",
             "mark_per_unit_end", "net", "leftover_cost", "cost_bought"]
_B = ST.B_KIND
_KIND_TEXT = {"stackable": "stackable items", "NX piece": "NX pieces", "equip piece": "equipment pieces"}
_B_TEXT = "; ".join(f"b = {v:g} for " + " and ".join(_KIND_TEXT.get(k, k) for k, x in _B.items() if x == v)
                    for v in ST.B_VALUES)
DEFS = {
    "strategy": "Pricing (owner's rule), per kind: buy any offer priced at or below fair x 10^(-b sigma) "
                f"and at least {ST.MIN_EDGE:.0%} below fair; list it at "
                + (f"once at fair - {1 - ST.SELL_LOC:.0%} (our store's price, rounded down to ...99), even below cost, "
                   if ST.SELL_LOC else "once at fair, never below cost / 0.97, ")
                + f"repriced to the current fair every {ST.REPRICE_MIN} min as fair moves, with no "
                f"'lowest offer - 1' cap. {_B_TEXT}; fair = {'fair_simple (stat scrolls, NX)' if ST.FAIR == 'simple' else 'fair_' + ST.FAIR}. "
                + ("Only the traded items (stat scrolls, NX) are bought. " if ST.TRADED_ONLY else "")
                + ("No stock limit and no mesos cap: what limits a position is the store's slots. " if ST.CAP_FRAC is None else
                   f"Stock limit (no mesos cap): at most max(1, {ST.CAP_FRAC:.0%} of the item's average units sold per 12 h) "
                   "held at once, stacks and pieces alike (known before the buy); a buy is cut to what fits. ")
                + "Stackable: Etc / Use / Setup items the game data "
                "lets stack, and any item ever seen listed more than 1 to a slot.",
    "selling": "Selling: each sale at or above our ask after we list gives us p(k) of its units, up to what we hold; "
               "k = how many other sellers' live offers sat below our ask when we listed or last repriced. p(k) is "
               "the chance per such sale that a REAL listing with k cheaper offers sold, measured on listings that "
               "ended before the window started (research/optimize/fill_check.py; the tables are shown above), only "
               "in hours when the scraper covered the whole market and far enough before the window that their sales "
               "were seen. It is not a share of buyers. Cheaper offers ahead of us make a sale much less likely to be "
               "ours. Optimistic case: p(k) at the upper end of its 90% interval. A window with no such listing data "
               "before it (the scraper's first, partial hours) is not measurable: no NET is shown for it and nothing is "
               "ranked on it. Listings of more than one unit sold less than this rule predicts, so stackable numbers "
               "are still on the optimistic side.",
    "J": "NET = what sold, after the 3% fee, minus its cost, plus (conservative mark - cost) for units still held "
         "at the window's end (the mark: a quick sale 1 sigma below fair, after the fee; no mark: a full loss). "
         "NET (optimistic): the same with the optimistic p(k). (Until 2026-10-11 the score was J: unsold stock "
         "counted only against an item, never for it.)",
    "slots": "Store slots: each of the 18 slots holds one stack or one piece. A stackable item takes one slot per full "
             "or partial stack it holds, ceil(units held / its stack limit): 100 for ores, gems, potions and scrolls, "
             "200 for monster drops (game_items.stack_limit); its buys merge into its stacks. Each equipment or NX "
             "piece takes its own slot from its buy until it sells (or its window's end). NET per slot-hour = NET / "
             "slot-hours.",
    "windows": "Each window is its own backtest run: buys in the window; sales, repricing and the end mark only up "
               "to the window's end; fair_v3 and p(k) fitted only on data from before the window's start. So the "
               "previous window is scored without the recent window's sales, and each window's stock left at its end "
               "is marked there.",
    "pass": f"Passes: NET > 0 in both windows and total NET >= {ST.PASS_J:,}. Passing items are ranked by NET per slot-hour "
            "over both windows (the Rank column). This list uses the recent window too, so it is hindsight. It needs "
            "both windows measured.",
    "store": f"{ST.SLOTS}-slot store, out of sample: the item list is chosen on the previous 12 h only (items with NET > 0 "
             "there, ranked by their NET per slot-hour there: the Rank prev column); the store then takes the recent "
             f"12 h's entries of the top {' / '.join(str(k) for k in ST.STORE_TOPS)} items of that list first come "
             f"first served (a buy is skipped when the slots it needs are not free at its time; units sold free theirs). Hindsight (in "
             "sample): the same store over both windows with the passing list, which was chosen on the same data: an "
             "upper bound, not a forecast. Both need the previous window measured.",
    "market": "Market: every sale seen in the 24 h (all kinds, all channels). Market edge: the most a perfect trader "
              "could have made buying units that sold below fair and selling them where later sales printed above "
              "fair, after the 3% fee: the exact best matching (a later, higher sale can take a unit from an earlier "
              "one). Equipment counts all stat rolls as one item; sold-on-first-sight quantities are often assumed "
              "(lower bounds).",
}


class Piecewise:
    """The chart's fair: each window's own fair_v3 object over its own time (the one its run decided with); before
    the first window, the first one's."""

    def __init__(self, parts):
        self.parts = sorted(parts, key=lambda p: p[0])     # [(from t, model)]

    def _which(self, times):
        starts = np.array([p[0] for p in self.parts])
        return np.clip(np.searchsorted(starts, times, side="right") - 1, 0, len(starts) - 1)

    def predict(self, key, times):
        times = np.asarray(times, float)
        f, s = np.full(len(times), np.nan), np.full(len(times), np.nan)
        w = self._which(times)
        for i, (_, m) in enumerate(self.parts):
            sel = w == i
            if sel.any():
                f[sel], s[sel] = m.predict(key, times[sel])
        return f, s

    def path(self, key, t0, t1, step_min=5.0):
        out = []
        for i, (a, m) in enumerate(self.parts):
            lo = t0 if i == 0 else max(t0, a)
            hi = t1 if i == len(self.parts) - 1 else min(t1, self.parts[i + 1][0])
            if hi > lo:
                p = m.path(key, lo, hi, step_min=step_min)
                out.append(p[(p.t >= lo) & (p.t < hi)] if len(p) else p)
        out = [p for p in out if len(p)]
        return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["t", "fair_log10", "sigma_log10"])


def lot_J(kb, kf, mark):
    """The score (NET) over one key's lots of one run: fills' P&L + (mark - cost) x units held at the run's end."""
    J = 0.0
    for r in kb.itertuples():
        f = kf[kf.lot_id == r.lot_id]
        J += ST.lot_score(f.pnl.sum(), r.units - f.units.sum(), mark * r.copy_factor, r.price_each)
    return J


def _keep(tag, record):
    """Cut a run's frames to what the export reads; lot ids tagged with the window (P / R)."""
    cols = {"items": ITEM_COLS, "buys": BUY_COLS if record else BUY_COLS[:6], "fills": FILL_COLS if record else
            ["key", "lot_id", "t_credit", "units", "pnl"], "epochs": EPOCH_COLS, "fair": FAIR_COLS}

    def keep(name, x):
        if not record and name in ("epochs", "fair"):
            return x.iloc[0:0]
        x = x[[c for c in cols[name] if c in x.columns]].copy() if len(x) else x
        if name in ("buys", "fills", "epochs") and len(x):
            x["lot_id"] = x.lot_id.str.replace("#", "#" + tag, n=1, regex=False)
        return x
    return keep


def by_key(res):
    """A window run's frames as {frame: {key: rows}} (and the empty frames)."""
    out = {"items": res["items"].set_index("key")}
    for f in ("buys", "fills", "epochs", "fair"):
        x = res[f]
        out[f] = {k: g for k, g in x.groupby("key")} if len(x) else {}
        out["empty_" + f] = x.iloc[0:0]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--context-h", type=float, default=24.0)   # (owner, 2026-10-11: 24 h before; was 12)
    ap.add_argument("--step-min", type=float, default=10.0)
    ap.add_argument("--swap", choices=("dir", "link"), default="dir",
                    help="dir: rename the folder in (default); link: --out is a symlink switched atomically (server)")
    ap.add_argument("--allow-fair-drift", action="store_true",
                    help="publish even when the chart's fair line differs from a run's recorded values")
    args = ap.parse_args(argv)
    t0 = time.time()
    wins = ST.windows()
    w0, w1 = wins[0][2], wins[-1][3]
    c0 = w0 - args.context_h / 24

    data = engine.load_data(key_start=w0)
    kind, stack = ST.kinds(data)
    sales, quotes = W.market_frames(data)
    W.load_equip_labels()   # each equipment copy's stats and factor in the item files
    data["sales"] = data["ev"] = None          # (memory: the runs read only the per-key structures)
    sales_by = {k: g for k, g in sales[(sales._t >= c0) & (sales._t <= w1)].groupby("key")}
    quotes_by = {k: g for k, g in quotes[(quotes.t >= c0) & (quotes.t <= w1)].groupby("key")}
    models = {n: engine.warm_fair_model(ST.FAIR, data, t_fit=a) for n, _, a, _, _ in wins}
    print(f"data and fair_v3 x{len(models)}: {time.time() - t0:.0f} s; {len(data['keys'])} keys "
          f"({sum(v == 'stackable' for v in kind.values())} stackable); T = {ST.T:.6f}", flush=True)
    runs, tables, unmeasured = {}, {}, {}
    for n, lab, a, b, _ in wins:
        try:
            tables[n] = (ST.load_table(n), ST.load_table(n, optimistic=True))
            for opt in (False, True):
                r = ST.run_window(data, n, kind, optimistic=opt, record=not opt, keep=_keep(LOT_TAG[n], not opt))
                print(f"run {lab}{' (optimistic)' if opt else ''}: {len(r['buys'])} buys, NET "
                      f"{r['items'].net.sum():,.0f}; {time.time() - t0:.0f} s", flush=True)
                runs[(n, opt)] = (by_key(r), r["cfg"])
                del r
        except ST.NotMeasurable as e:            # no usable fill table for the window: no J, nothing ranked on it
            unmeasured[n] = getattr(e, "reason", str(e))   # (no file paths: it is shown on the page)
            tables.pop(n, None)
            for opt in (False, True):
                runs.pop((n, opt), None)
            print(f"{lab}: NOT MEASURABLE ({e})", flush=True)
    del data
    if len(unmeasured) == len(wins):
        raise SystemExit(f"no window is measurable: {unmeasured}")

    res = W.publish(args.out, args.swap, lambda tmp: _write(args, tmp, wins, models, kind, stack, sales, quotes,
                                                             sales_by, quotes_by, runs, tables, unmeasured, c0, w0, w1))
    m = res["meta"]
    num = lambda v: "not measurable" if v is None else f"{v:,.0f}"   # noqa: E731
    stores = lambda o: ", ".join(f"top {k}: {v:,.0f}" for k, v in o.items()) if o else "not measurable"  # noqa: E731
    print(f"{len(res['rows'])} items ({m['n_passing']} passing) -> {args.out}; J {num(m['totals']['J'])} (prev "
          f"{num(m['totals']['J_prev'])}, recent {num(m['totals']['J_recent'])}; optimistic {num(m['totals']['J_alt'])}); "
          f"store out of sample {stores(m['store'])}; hindsight {stores(m['store_hindsight'])}"
          f"; J checks: {m['j_check']}; fair check {m['fair_check']}; {time.time() - t0:.0f} s")


def _write(args, tmp, wins, models, kind, stack, sales, quotes, sales_by, quotes_by, runs, tables, unmeasured, c0, w0,
           w1):
    """Every item file and items.json into tmp, with every check (raises on a failure). unmeasured: {window name:
    reason} for windows without a usable fill table (no runs: their J are None and nothing is ranked on them)."""
    gen = int(time.time() * 1000)
    all_names = [w[0] for w in wins]
    names = [n for n in all_names if n not in unmeasured]         # the measured windows
    both_measured = len(names) == len(all_names)
    split = {n: (a, b) for n, _, a, b, _ in wins}
    chart = Piecewise([(split[n][0], models[n]) for n in all_names])
    lot_end = lambda lot: next(split[n][1] for n in names if "#" + LOT_TAG[n] in lot)
    # the chart's fair against what each run recorded (its own fair object)
    fair_pts, fair_worst = 0, 0.0
    for n in names:
        for key, h in runs[(n, False)][0]["fair"].items():
            h = h[h.fair_src == ST.FAIR]
            if not len(h):
                continue
            fl, _ = models[n].predict(key, h.t.values.astype(float))
            ok = np.isfinite(fl) & (h.fair.values > 0)
            if ok.any():
                fair_worst = max(fair_worst, float(np.max(np.abs(10 ** fl[ok] / h.fair.values[ok] - 1))))
                fair_pts += int(ok.sum())
    drift = fair_worst > W.FAIR_TOL
    if drift and not args.allow_fair_drift:
        raise SystemExit(f"fair check failed: max relative difference {fair_worst:.2e} > {W.FAIR_TOL:g} "
                         f"(--allow-fair-drift publishes anyway)")

    rows, cands = [], {(n, opt): [] for n in names for opt in (False, True)}
    j_mis, j_nan, c_mis = 0, 0, 0
    for key in sorted(kind):
        kd, b = kind[key], ST.B_KIND[kind[key]]
        J, J_alt, sh_w, it_w, kb_all, kf_all, ke_all, hf_all, n_ent = {}, {}, {}, {}, [], [], [], [], 0
        for n in names:
            _, _, a, e, _ = next(w for w in wins if w[0] == n)
            for opt in (False, True):
                R = runs[(n, opt)][0]
                it = R["items"].loc[key]
                mark = it.mark_per_unit_end if pd.notna(it.mark_per_unit_end) else 0.0   # unpriced: leftovers at 0
                kb = R["buys"].get(key, R["empty_buys"])
                kf = R["fills"].get(key, R["empty_fills"])
                Jk = lot_J(kb, kf, mark)
                y = it.net if pd.notna(it.mark_per_unit_end) else it.realized - it.leftover_cost   # (no mark: at 0)
                if pd.isna(y):
                    j_nan += int(len(kb) > 0)
                elif abs(Jk - y) > 0.01:
                    j_mis += 1
                cs = ST.candidates(kb[["key", "lot_id", "t", "units", "price_each", "copy_factor"]],
                                   kf[["lot_id", "t_credit", "units", "pnl"]], {key: mark}, stack, e) if len(kb) else []
                if abs(sum(c.J for c in cs) - Jk) > 0.01:
                    c_mis += 1
                cands[(n, opt)] += cs
                if opt:
                    J_alt[n] = Jk
                    continue
                J[n], it_w[n], n_ent = Jk, it, n_ent + len(cs)
                sh_w[n] = sum(t1 - t0 for c in cs for t0, t1 in c.iv) / ST.HOUR
                kb_all.append(kb)
                kf_all.append(kf)
                ke_all.append(R["epochs"].get(key, R["empty_epochs"]))
                hf_all.append(R["fair"].get(key, R["empty_fair"]))
        kb, kf, ke = (pd.concat(x, ignore_index=True) for x in (kb_all, kf_all, ke_all))
        kf = kf.assign(t=kf.t_credit) if len(kf) else kf.assign(t=[])
        hf = pd.concat([h for h in hf_all if len(h)], ignore_index=True) if any(len(h) for h in hf_all) else None
        it = it_w[names[-1]]
        series, x = W.item_series(key, it["name"], chart, ST.FAIR, None, c0, w0, w1, args.step_min,
                                  quotes_by.get(key, quotes.iloc[0:0]), sales_by.get(key, sales.iloc[0:0]),
                                  kb, kf, ke, hf, generated_ms=gen, lot_end=lot_end)
        series["kind"], series["a"], series["b"] = kd, b, b * ST.SELL_FRAC
        series["windows"] = {n: dict(J=W.rnd(J[n], 7), J_alt=W.rnd(J_alt[n], 7)) if n in J else None
                             for n in all_names}
        W.write_json(os.path.join(tmp, "item", W.item_file(key) + ".json"), series)
        Jt, sh = sum(J.values()), sum(sh_w.values())
        nb = int(sum(it_w[n].buys for n in names))
        ub = sum(it_w[n].units_bought for n in names)
        us = sum(it_w[n].units_sold for n in names)
        cost = sum(it_w[n].cost_bought for n in names)   # what the buys cost (ROI = NET / cost)
        s = sales_by.get(key, sales.iloc[0:0])
        s = s[(s._t >= w0) & (s._t <= w1)]
        q = quotes_by.get(key, quotes.iloc[0:0])
        rows.append({
            "key": key, "name": it["name"], "category": it["group"], "kind": kd, "a": b, "b": b * ST.SELL_FRAC,
            **{f"J_{n}": W.rnd(J[n], 7) if n in J else None for n in all_names}, "J": W.rnd(Jt, 7),
            **{f"J_alt_{n}": W.rnd(J_alt[n], 7) if n in J_alt else None for n in all_names},
            "J_alt": W.rnd(sum(J_alt.values()), 7),
            "slot_hours": W.rnd(sh, 4),
            "slot_hours_prev": W.rnd(sh_w[all_names[0]], 4) if all_names[0] in sh_w else None,
            "J_per_slot_hour": W.rnd(Jt / max(sh, ST.MIN_SLOT_H), 5) if nb else None,
            "entries": n_ent,
            "windows_pos": int(sum(v > 0 for v in J.values())),
            "passes": bool(ST.passes(J.values(), Jt)) if both_measured else None,   # (needs both windows)
            "buys": nb, "bought": W.rnd(ub, 6), "sold": W.rnd(us, 6),
            "sell_through": W.rnd(us / ub, 3) if ub else None,   # (the Sell rate column: units sold / bought)
            "cost": W.rnd(cost, 7) if nb else None,
            "roi": W.rnd(Jt / cost, 5) if nb and cost > 0 else None,   # NET / what was paid (owner, 2026-10-11)
            "realized": W.rnd(sum(it_w[n].realized for n in names), 7),
            "mkt_sales": len(s), "mkt_units": int(s.quantity.sum()), "mkt_mesos": W.rnd((s.price_each * s.quantity).sum(), 7),
            "med_price": W.rnd(s.price_each.median(), 6) if len(s) else None,
            "quotes": int(((q.t >= w0) & (q.t <= w1)).sum()),
            "mkt_edge": W.rnd(x["mkt_edge"], 7), "matched_units": W.rnd(x["matched_units"], 6),
            "fair_end": W.rnd(x["fair_end"]), "fair_src": x["fair_src"],
        })
    if j_mis or c_mis:
        raise SystemExit(f"J check failed: {j_mis} item-windows where NET per lot != the engine's net, "
                         f"{c_mis} where the store candidates do not add up to J")

    # rankings: hindsight (passing, both windows) and out of sample (previous window only)
    passing = sorted((r for r in rows if r["passes"]), key=lambda r: (-r["J_per_slot_hour"], r["key"]))
    for i, r in enumerate(passing):
        r["rank"] = i + 1
    first, last = all_names[0], all_names[-1]
    prev_ok = first in names and last in names          # the out-of-sample store: list on prev, store on recent
    prev_rank = ST.rank_items(cands[(first, False)]) if prev_ok else []
    by_row = {r["key"]: r for r in rows}
    for i, (score, key, _, _) in enumerate(prev_rank):
        by_row[key]["rank_prev"] = i + 1
        by_row[key]["J_per_slot_hour_prev"] = W.rnd(score, 5)
    store, store_alt, hind, hind_alt = ({}, {}, {}, {}) if prev_ok else (None, None, None, None)
    both = lambda opt: cands[(first, opt)] + cands[(last, opt)]   # noqa: E731
    top = max(ST.STORE_TOPS)
    for k in (ST.STORE_TOPS if prev_ok else ()):
        lst = {key for _, key, _, _ in prev_rank[:k]}
        Js, per = ST.store_fcfs(cands[(last, False)], lst)
        store[k], store_alt[k] = W.rnd(Js, 8), W.rnd(ST.store_fcfs(cands[(last, True)], lst)[0], 8)
        pl = {r["key"] for r in passing[:k]}
        Jh, per_h = ST.store_fcfs(both(False), pl)
        hind[k], hind_alt[k] = W.rnd(Jh, 8), W.rnd(ST.store_fcfs(both(True), pl)[0], 8)
        if k == top:
            for r in rows:
                r[f"J_store{k}"] = W.rnd(per[r["key"]], 7) if r["key"] in per else None
                r[f"J_store{k}_hindsight"] = W.rnd(per_h[r["key"]], 7) if r["key"] in per_h else None
    if not prev_ok:
        for r in rows:
            r[f"J_store{top}"] = r[f"J_store{top}_hindsight"] = None
    gone = {f"{p}_{n}" for n in unmeasured for p in ("J", "J_alt")}
    tot = lambda c: None if c in gone else W.rnd(sum(r.get(c) or 0 for r in rows), 9)   # noqa: E731
    cfg = runs[(names[-1], False)][1]
    tab = lambda t: dict(cutoff_ms=W.ms(t[0]["cutoff"]), labels=t[0]["labels"], p=[W.rnd(v, 3) for v in t[0]["p"]],
                         se=[W.rnd(v, 2) for v in t[0]["se"]], p_optimistic=[W.rnd(v, 3) for v in t[1]["p"]],
                         n_intervals=t[0]["n_intervals"], thin_bins=t[0]["thin_bins"])
    meta = {
        "generated_ms": gen, "snapshot_ms": W.ms(ST.T), "window_ms": [W.ms(w0), W.ms(w1)],
        "context_ms": W.ms(c0), "fair_model": ST.FAIR, "run_fair_model": ST.FAIR, "fair_step_min": args.step_min,
        "fair_check": {"points": fair_pts, "max_rel_diff": fair_worst, "tolerance": W.FAIR_TOL, "drift": drift},
        "windows": [dict(name=n, label=l, start_ms=W.ms(a), end_ms=W.ms(b), fair_t_fit_ms=W.ms(a),
                         measured=n not in unmeasured, not_measurable=unmeasured.get(n),
                         fill_table=tab(tables[n]) if n in tables else None) for n, l, a, b, _ in wins],
        "n_measured": len(names),
        "store_reason": None if prev_ok else ("needs both windows measured; not measurable: "
                                              + "; ".join(f"{n}: {r}" for n, r in unmeasured.items())),
        "params": W.scalp_params(cfg, tables[names[-1]][0]),
        "pass_J": ST.PASS_J, "slots": ST.SLOTS, "store": store, "store_alt": store_alt, "store_hindsight": hind,
        "store_hindsight_alt": hind_alt, "n_passing": len(passing) if both_measured else None,
        "n_ranked_prev": len(prev_rank) if prev_ok else None,
        "opt_z": ST.OPT_Z, "defs": DEFS,
        "totals": {**{c: tot(c) for c in ("J", "J_prev", "J_recent", "J_alt", "J_alt_prev", "J_alt_recent", "buys",
                                         "bought", "sold", "realized", "mkt_units", "mkt_mesos", "mkt_edge",
                                         "slot_hours")},
                   "J_positive_items": W.rnd(sum(r["J"] for r in rows if r["J"] > 0), 9)},
        "j_check": {"mismatches": j_mis, "candidate_mismatches": c_mis, "unmarked_engine_nan": j_nan},
    }
    W.write_json(os.path.join(tmp, "items.json"), {"meta": meta, "items": rows})
    return dict(rows=rows, meta=meta)


if __name__ == "__main__":
    main()
