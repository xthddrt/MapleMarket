"""Owner, 2026-10-11: a units cap for every kind (stackables and pieces): at most F x the item's units sold in the last
12 h held at once (engine.volume_at's 12 h average, known before the buy). Recent 12 h window, current Scalp settings
otherwise. Variants: no cap, F = 10% / 20%, with and without "at least 1" (a floor of 1 lets a first unit of a thinly
traded item through). Also prints, for named items (default the Ink-and-Wash Painting Name Tag Ring), their 12 h volume
at each no-cap buy and the smallest F that lets that buy through without the floor."""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import strategy as ST  # noqa: E402
import engine  # noqa: E402

WATCH = sys.argv[1:] or ["Ink-and-Wash Painting Name Tag Ring"]


def cap_fn(F, floor):
    return lambda key, avg12: max(1.0, F * avg12) if floor else F * avg12


VARIANTS = {"no cap": None,
            "10%, at least 1": cap_fn(0.10, True),
            "20%, at least 1": cap_fn(0.20, True),
            "10%, no floor": cap_fn(0.10, False),
            "20%, no floor": cap_fn(0.20, False)}

if __name__ == "__main__":
    T = engine.T_END
    data = engine.load_data(key_start=T - 1.0)
    kind, stack = ST.kinds(data)
    _, _, w0, w1, _ = ST.window("recent")
    engine.warm_fair_model("v3", data, t_fit=w0)
    names = {k: getattr(kd, "name", None) or getattr(kd, "item_name", None) for k, kd in data["keys"].items()}
    rows = []
    for label, fn in VARIANTS.items():
        r = ST.run_window(data, "recent", kind, cap_units_fn=fn)
        it, bu = r["items"], r["buys"]
        row = {"variant": label, "buys": int(it.buys.sum()), "units": round(it.units_bought.sum()),
               "spent": round(it.cost_bought.sum()), "peak_at_once": round(it.max_capital.sum()),
               "realized": round(it.realized.sum()), "J": round(it.net_mark_le_cost.sum()),
               "units_sold": round(it.units_sold.sum())}
        for kd in ST.KINDS:
            x = it[it.key.map(kind) == kd]
            row[f"spent_{kd}"] = round(x.cost_bought.sum())
            row[f"J_{kd}"] = round(x.net_mark_le_cost.sum())
        rows.append(row)
        print(row, flush=True)
        if fn is None:   # the watched items' buys: their 12 h volume when bought
            for k, kd in data["keys"].items():
                nm = names.get(k)
                if nm not in WATCH:
                    continue
                for _, b in bu[bu.key == k].iterrows():
                    cfg = {**engine.DEFAULT, **r["cfg"][ST.B_VALUES[0]]}
                    _, avg12 = engine.volume_at(kd, b.t - cfg["data_lag_min"] / 1440, cfg)   # (as the engine's cap)
                    print(f"  {nm} ({kind[k]}): bought {b.units:g} at {b.price_each:,.0f}; units sold per 12 h before "
                          f"the buy {avg12:.2f} -> without the floor needs F >= {1 / avg12 if avg12 else float('inf'):.0%}",
                          flush=True)
    pd.DataFrame(rows).to_csv(os.path.join(HERE, "cap_test_volume.csv"), index=False)
