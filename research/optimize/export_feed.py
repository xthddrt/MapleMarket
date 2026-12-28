"""The pricing feed for the scraping PCs (their buy check): every item's current fair price (strategy.FAIR's model)
and sigma, the buy limit by the settled rule and the stock limit, from the newest snapshot.

    <repo>/.venv-research/Scripts/python <repo>/research/optimize/export_feed.py [--out central/feed_web]
(research/optimize/refresh_scalp.py --feed runs it every 15 minutes on desk1, after fetching and rebuilding the fair
events, and pushes it; the central server serves it at GET /api/feed with the PCs' upload token.)

The rules are research/optimize/strategy.py's (owner, 2026-10-10; don't change them without asking):
  buy any offer at or below  buy_limit = min(fair x 10^(-b x sigma), fair x (1 - strategy.MIN_EDGE))  (b per kind:
  strategy.B_KIND, 1.0 for all; MIN_EDGE 0.25: every buy at least 25% below fair, owner 2026-10-11; equipment pieces
  also at or below fair / (1 + strategy.MIN_ROI_KIND));
  sell at fair x strategy.SELL_LOC (1.0 since 2026-11-16, 0.94 before; the store rounds it down to ...99), even below cost;
  no stock limit (owner, 2026-10-11: stock_cap None; with strategy.CAP_FRAC set it would be max(1, CAP_FRAC x the
  item's average units sold per 12 h), the 12 h average as engine.volume_at: the trailing 24 h halved, or the units
  so far scaled by the covered span when the item's first sale is under 24 h old, at least 6 h); slot_units: one
  store slot's units (the stack limit; 1 for a piece), for the buy filter.
fair and sigma are the model's values just after the snapshot's last scan (each uses only what was seen before it).
Writes central/feed_web/items.json: {"meta": {...}, "items": [{key, item_id, name, kind, fair, sigma_log10, buy_limit,
sell_at, stock_cap, avg_units_12h, sales_24h, last_sale_ms, stat_typical}]} (only items the model can price), plus an empty item/
folder (the publishing check's layout). Written to a temporary folder, checked, then swapped in.
"""
import argparse
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(RESEARCH, "fairprice"), os.path.join(RESEARCH, "fairprice", "harness"), RESEARCH,
                os.path.join(RESEARCH, "backtest")]
import mm_paths  # noqa: E402
import data as H  # noqa: E402
import fair_v3  # noqa: E402
import fair_simple  # noqa: E402
import export_web as W  # noqa: E402
import strategy as ST  # noqa: E402
sys.path.insert(0, mm_paths.REPO)
from trade_items import NX_LIKE, RECHARGE  # noqa: E402

OUT = os.path.join(mm_paths.WORK, "feed_web") if mm_paths.WORK else os.path.join(mm_paths.REPO, "central", "feed_web")
VOL_MIN_COVER_H = 6.0   # engine.volume_at's default (cfg vol_min_cover_h)
STATS = os.path.join(mm_paths.REPO, "central", "item_stats.json")   # research/optimize/export_item_stats.py
MF_PARAMS = os.path.join(mm_paths.REPO, "central", "mesos_filter_params.json")        # refresh_scalp.py --feed, ~hourly
MF_DEFAULT = os.path.join(mm_paths.REPO, "research", "optimize", "mesos_filter_params.json")   # committed fallback
MF_MAX_AGE_H = 24        # older than this: the committed parameters instead


def factors_for_feed():
    """{updated, pi, anchors: {nx, scroll: {fair, r, b}}} from central/factors_web/factors.json, or None."""
    import json
    p = os.path.join(mm_paths.REPO, "central", "factors_web", "factors.json")
    try:
        d = json.load(open(p, encoding="utf-8"))
        return {"updated": d["updated"], "pi": d["pi"], "anchors": d["anchors"]}
    except (OSError, ValueError, KeyError):
        return None


def mesos_filter_params():
    """The buy rule's parameters (buy_rule.py; research/optimize/mesos_filter.py): the hourly measured ones when fresh,
    else the committed ones; with the trading mesos M (strategy.TRADING_MESOS) and which rule is live."""
    import json
    p = None
    for path in (MF_PARAMS, MF_DEFAULT):
        try:
            if path == MF_PARAMS and time.time() - os.path.getmtime(path) > MF_MAX_AGE_H * 3600:
                continue
            p = dict(json.load(open(path, encoding="utf-8")), source=os.path.basename(os.path.dirname(path)))
            break
        except (OSError, ValueError):
            continue
    if p is None:
        return None
    p["trading_mesos"] = ST.TRADING_MESOS
    p["rule"] = ST.BUY_RULE
    return p


def location_factors():
    """research/location/location_factors.json (the channel x room multiplier grid), or None."""
    import json
    try:
        with open(os.path.join(mm_paths.REPO, "research", "location", "location_factors.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def item_stats(snapshot_ms):
    """(the item stats file, {key: {net, cost, roi, buys}}) if it's fresh enough (its snapshot at most
    strategy.STATS_MAX_AGE_MIN before this feed's), else (None, {})."""
    import json
    try:
        d = json.load(open(STATS, encoding="utf-8"))
    except (OSError, ValueError):
        return None, {}
    if snapshot_ms - d["snapshot_ms"] > ST.STATS_MAX_AGE_MIN * 60000:
        return None, {}
    return d, d["items"]


def avg_units_12h(t_sales, units, t):
    """engine.volume_at's average units sold per 12 h, from the sales known before t."""
    keep = t_sales < t
    ts, us = t_sales[keep], units[keep]
    if not len(ts):
        return 0.0
    span = t - ts.min()
    if span >= 1.0:
        return float(us[ts >= t - 1.0].sum()) / 2.0
    return float(us.sum()) * 0.5 / max(span, VOL_MIN_COVER_H / 24)


def write(tmp, ev, model, gen, n_sales=None):
    T = H.T_END
    t_now = T + 1.0 / 86400   # just after the last scan: everything seen counts
    keys = ev.all_keys()
    stack = ST.stackable(keys, mm_paths.DB)
    limits = ST.stack_limits(mm_paths.DB)
    stats_file, stats = item_stats(W.ms(T))
    # equipment copies are priced by their stats (equip_value.py, owner 2026-10-11): each item's typical copy's score
    import sqlite3
    import equip_value as EV
    _db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    try:
        typical = EV.typical_scores(_db)
    finally:
        _db.close()
    rows = []
    for key in keys:
        fl, sg = model.predict(key, np.array([t_now]))
        fl, sg = float(fl[0]), float(sg[0])
        if not (np.isfinite(fl) and np.isfinite(sg)):
            continue   # the model can't price it (too few sales): nothing to buy by
        info = ev.info(key).to_dict()
        kind = ("NX piece" if int(info["item_id"]) // 10000 in RECHARGE   # (a star or bullet set: one slot, one item at
                # its price, bought, sold and swapped as an NX piece; owner 2026-11-19. Its game stack limit is its charge)
                else "stackable" if key in stack else "NX piece" if info.get("is_cash") or int(info["item_id"]) in NX_LIKE
                else "equip piece")   # (NX_LIKE: traded as NX, owner 2026-10-16)
        s = ev.sales_of(key)
        avg12 = avg_units_12h(s.t_known.values.astype(float), s.quantity.values.astype(float), t_now)
        fair = 10 ** fl
        cap_fn = ST.units_cap({key: kind})
        rows.append({
            "key": key, "item_id": int(info["item_id"]), "name": info["item_name"], "kind": kind,
            "fair": W.rnd(fair, 6), "sigma_log10": W.rnd(sg, 4),
            # (equipment pieces also at >= MIN_ROI_KIND ROI before fees: price <= fair / 1.5; the buyer scales the
            # limit by the copy factor, so it holds on the copy's fair)
            "buy_limit": W.rnd(min(fair * 10 ** (-ST.B_KIND[kind] * sg), fair * (1 - ST.MIN_EDGE),
                                   fair / (1 + ST.MIN_ROI_KIND.get(kind, 0.0))), 6),
            "sell_at": W.rnd(fair * ST.SELL_LOC if ST.SELL_LOC else fair * 10 ** (ST.B_KIND[kind] * ST.SELL_FRAC * sg), 6),
            "stock_cap": None if cap_fn is None else W.rnd(cap_fn(key, avg12), 4),
            # units in one store slot: the stack limit for a stackable item (game_items.stack_limit), 1 for a piece
            "slot_units": ST.stack_limit_of(key, limits) if kind == "stackable" else 1,
            "avg_units_12h": W.rnd(avg12, 4),
            # the item's last 24 h in the backtest (None: no stats; 0 / None: not bought there)
            "net_24h": (stats[str(key)]["net"] if str(key) in stats else 0.0) if stats_file else None,
            "roi_24h": stats[str(key)]["roi"] if str(key) in stats else None,
            "sales_24h": int((s.t_known >= t_now - 1.0).sum()),
            "n_sales": int((n_sales or {}).get(int(info["item_id"]), 0)),   # (the buyer needs >= meta min_sales)
            "last_sale_ms": W.ms(float(s.t_known.max())) if len(s) else None,
            # an equipment piece's typical copy's stats score (equip_value.typical_scores; None: too few sold copies
            # with verified stats, so its copies can't be priced and aren't bought)
            "stat_typical": W.rnd(typical[int(info["item_id"])], 6) if kind == "equip piece" and int(info["item_id"]) in typical else None,
        })
    meta = {"generated_ms": gen, "snapshot_ms": W.ms(T), "fair_model": ST.FAIR,
            "sigma_group": (getattr(model, "fit_info", None) or {}).get("sigma_group"),
            "rule": "buy at or below buy_limit = min(fair x 10^(-b x sigma_log10), fair x (1 - min_edge)); sell at sell_at "
                    + ("(fair x sell_loc, rounded down to ...99 by the store; even below cost); " if ST.SELL_LOC
                       else "(never below cost / 0.97); ")
                    + ("no cap on units held" if ST.units_cap({}) is None else "hold at most stock_cap units"),
            "b": ST.B_KIND, "sell_frac": ST.SELL_FRAC, "sell_loc": ST.SELL_LOC, "cap_frac": ST.CAP_FRAC, "min_edge": ST.MIN_EDGE, "min_roi_kind": ST.MIN_ROI_KIND,
            "min_sales": ST.engine.DEFAULT["K"],   # owner, 2026-10-11: as the backtest, no buy of an item with fewer sales known
            "buy_filter_net": ST.BUY_FILTER_NET, "buy_filter_slot_gain": ST.BUY_FILTER_SLOT_GAIN,
            "buy_filter_roi": ST.BUY_FILTER_ROI, "buy_filter_roi_kind": ST.BUY_FILTER_ROI_KIND,
            "buy_filter": "item net_24h >= buy_filter_net; (fair - price) x slot_units >= buy_filter_slot_gain; "
                          "fair / price - 1 >= buy_filter_roi (buy_filter_roi_kind for its kind); before the 3% fee",
            "stats_snapshot_ms": stats_file["snapshot_ms"] if stats_file else None,
            "stats_window": stats_file["window"] if stats_file else None,
            "equip_factors": {"attack": EV.ATTACK_FACTOR, "main": EV.MAIN_FACTOR, "wdef": EV.WDEF_FACTOR},
            # where an item sells for more (owner, 2026-10-11; research/location/location_premium.py): a store opened in
            # channel c, room r prices at fair x location.multiplier[c][r] (None: no factors saved yet)
            "location": location_factors(),
            # the live buy rule by trading mesos (owner, 2026-10-12; buy_rule.py): its parameters, M, and which rule
            # is live (strategy.BUY_RULE: "mesos", or "limit" for the buy_limit + filters above)
            "mesos_filter": mesos_filter_params(),
            # the buy and list factors (OWNER_DECISIONS 27; research/optimize/refresh_factors.py -> central/factors_web):
            # buy_rule buys at or under b(fair) x fair, store lists at r(fair) x fair x the room factor; None: the old rule
            "factors": factors_for_feed(),
            "fee": 0.03, "n_items": len(rows)}
    W.write_json(os.path.join(tmp, "items.json"), {"meta": meta, "items": rows})
    for r in rows:   # (the publishing check expects one item file per row: a one-line copy of the row)
        W.write_json(os.path.join(tmp, "item", W.item_file(r["key"]) + ".json"), {"generated_ms": gen, **r})
    return len(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--swap", choices=("dir", "link"), default="dir")
    args = ap.parse_args(argv)
    t0 = time.time()
    raw = H.load_events(index=False)
    ev = fair_v3.item_events(raw)
    # each item's sales known so far, every sale counted, fat fingers included (owner, 2026-10-11 night: "we should never
    # disregard or remove trades"): the backtest's minimum (engine K) before an item is traded
    s = raw.sales
    n_sales = s.groupby(s.item_id.astype(int)).size().to_dict()
    # stat scrolls and NX by fair_simple (owner, 2026-10-11 evening), other items by fair_v3; constants (fair_v3's,
    # fair_simple's group sigmas) from all the data up to now
    # (the item events made above, not again inside from_db: the same events, ~15 s)
    model = (fair_simple.FairModel.from_db(t_fit=H.T_END + 1e-6, item_events=ev) if ST.FAIR == "simple"
             else fair_v3.FairModel.from_db(t_fit=H.T_END + 1e-6))
    gen = int(time.time() * 1000)
    n = W.publish(args.out, args.swap, lambda tmp: write(tmp, ev, model, gen, n_sales))
    print(f"feed: {n} items priced -> {args.out} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
