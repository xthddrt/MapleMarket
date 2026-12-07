"""Parity test: the live buyer's equipment rule (equip_feed.py on export_equip_deviation.equip_table) against the
prices the Equipment tab shows (export_equip_deviation.run; owner, 2026-11-21: "whatever those logic would have said to
bought we buy and rest we dont"). For a sample of the last 24 h's copies priced from 3+ identical sales, the table is
rebuilt as known just before the copy was seen, and the buyer's n, fair and cheapest other listing must equal the tab's;
the group key from the raw stats must equal the tab's for every listing's stats.
The fair no longer matches since 2026-12-07: export_equip_deviation is the model before's (half the 10th-percentile ask),
equip_feed.price the one formula's (fair_formula.py; tests/test_sales_fair.py and equip_feed.self_check cover it).

    <repo>/.venv-research/bin/python research/optimize/test_equip_feed.py [--sample 1500]
"""
import argparse
import os
import sqlite3
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import export_equip_deviation as X  # noqa: E402
import mm_paths  # noqa: E402
EF = X.EF


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=1500)
    a = ap.parse_args(argv)
    db = sqlite3.connect(f"file:{mm_paths.DB}?mode=ro", uri=True)
    bad = 0
    stats = [s for (s,) in db.execute("SELECT DISTINCT stats FROM listings WHERE stats_checked = 1 AND stats IS NOT NULL LIMIT 200000")]
    for s in stats:
        _, left, final = X.parse(s)
        want = EF.key_of(final, left) if left is not None else None
        bad += EF.copy_key(s) != want
    print(f"group keys: {len(stats):,} distinct stats, {bad} differ from the tab's")
    m = X.run(mm_paths.DB)
    t, P, ns = m["t"], m["fair"], m["ns"]
    pool = np.flatnonzero(m["ident"] & (t >= t.max() - 24 * 3600e3))
    rng = np.random.default_rng(0)
    pick = rng.choice(pool, min(a.sample, len(pool)), replace=False)
    miss = {"n": 0, "fair": 0, "c1": 0, "nogroup": 0}
    for i in pick:
        item, c = int(m["item"][i]), int(m["cell"][i])
        tab = X.equip_table(m, int(t[i]), items={item})
        final, L = m["finals"][item][c]
        g = tab.get(str(item), {}).get(EF.key_of(final, L))
        if g is None:
            miss["nogroup"] += 1
            continue
        serial = m["serials"][m["serial"][i]] if m["serial"][i] >= 0 else None
        p = EF.price(g, m["sellers"][m["seller"][i]], serial, int(t[i]))
        c1 = round(10 ** m["c1"][i]) if np.isfinite(m["c1"][i]) else None
        if p is None or p["n"] != ns[i]:
            miss["n"] += 1
            continue
        miss["fair"] += abs(np.log10(p["raw"]["fair"]) - P[i]) > 1e-9   # (raw: before the buyer's demand discount)
        miss["c1"] += p["raw"]["c1"] != c1
        # (the buy decision is no longer this exporter's: since 2026-11-28 it is equip_feed.value / price's base and bid,
        #  which research/lean/equip.py calls itself for the tab; here only the list side's fair and cheapest listing)
    print(f"{len(pick):,} copies of the last 24 h (of {len(pool):,} priced from 3+ identical sales): mismatches {miss}")
    assert bad == 0 and not any(miss.values()), "the buyer's equipment rule differs from the tab's"
    print("parity ok")


if __name__ == "__main__":
    main()
