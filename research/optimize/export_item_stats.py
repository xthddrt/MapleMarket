"""Each item's NET and ROI over the last 24 h, for the live buyer's item filter (owner, 2026-10-11): the Scalp strategy
over strategy.BACKTEST_WINDOW as one run (the Backtest tab's run; the recent 12 h while the 24 h isn't measurable),
unlimited slots. Written to central/item_stats.json; research/optimize/export_feed.py puts it into the pricing feed
(net_24h, roi_24h per item) and the buyer applies strategy.BUY_FILTER_NET / BUY_FILTER_ROI with it.
refresh_scalp.py --feed runs this once an hour (when the file is over STATS_EVERY_MIN old).

    .venv-research/Scripts/python.exe research/optimize/export_item_stats.py
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy as ST  # noqa: E402
import engine  # noqa: E402

OUT = os.path.join(ST.mm_paths.REPO, "central", "item_stats.json")


def main():
    t0 = time.time()
    wname = ST.BACKTEST_WINDOW[0]
    try:
        ST.load_table(wname)
    except ST.NotMeasurable as e:
        print(f"the {ST.BACKTEST_WINDOW[1]} isn't measurable ({e}): the recent 12 h instead", flush=True)
        wname = "recent"
    _, label, w0, w1, _ = ST.window(wname)
    data = engine.load_data(key_start=w0)
    kind, _ = ST.kinds(data)
    engine.warm_fair_model(ST.FAIR, data, t_fit=w0)
    res = ST.run_window(data, wname, kind)
    items = {}
    for r in res["items"].itertuples():
        if not r.buys:
            continue
        cost = float(r.cost_bought)
        items[str(r.key)] = {"net": round(float(r.net), 2), "cost": round(cost, 2),
                             "roi": round(float(r.net) / cost, 5) if cost > 0 else None, "buys": int(r.buys)}
    ms = lambda jd: int(round((jd - 2440587.5) * 86400000))
    out = {"generated_ms": int(time.time() * 1000), "snapshot_ms": ms(ST.T), "window": label,
           "window_ms": [ms(w0), ms(w1)], "items": items}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    os.replace(tmp, OUT)
    tot_net = sum(v["net"] for v in items.values())
    print(f"item stats over the {label}: {len(items)} items bought, NET {tot_net:,.0f} -> {OUT}; {time.time() - t0:.0f} s",
          flush=True)


if __name__ == "__main__":
    main()
