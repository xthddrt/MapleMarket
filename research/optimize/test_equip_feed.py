"""Parity test: the live buyer's equipment rule (equip_feed.py on export_equip_deviation.equip_table) against the
equipment model the Equipment tab shows (owner, 2026-11-21: "whatever those logic would have said to bought we buy and
rest we dont"). For a sample of the last 24 h's copies priced from 3+ identical sales, the table is rebuilt as known
just before the copy was seen, and the buyer's n, fair and cheapest other listing must equal the model's; the group key
from the raw stats must equal the model's cell for every listing's stats.

    <repo>/.venv-research/bin/python research/optimize/test_equip_feed.py [--sample 1500]
"""
import argparse
import os
import sqlite3
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "equip_scrolled")]
import export_equip_deviation as X  # noqa: E402
import mm_paths  # noqa: E402
EF = X.EF


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=1500)
    a = ap.parse_args(argv)
    import cells
    db = sqlite3.connect(f"file:{mm_paths.DB}?mode=ro", uri=True)
    bad = 0
    stats = [s for (s,) in db.execute("SELECT DISTINCT stats FROM listings WHERE stats_checked = 1 AND stats IS NOT NULL LIMIT 200000")]
    for s in stats:
        left, final = cells.parse(s)
        want = EF.key_of(final, left) if left is not None else None
        bad += EF.copy_key(s) != want
    print(f"group keys: {len(stats):,} distinct stats, {bad} differ from cells.parse")
    import model
    m = model.run(mm_paths.DB)
    D, P, ident, ns = m["D"], m["fair"], m["ident"], m["ns"]
    t_end = np.max(D.t)
    pool = np.where(ident & np.isfinite(P) & (D.t >= t_end - 24 * 3600e3))[0]
    rng = np.random.default_rng(0)
    pick = rng.choice(pool, min(a.sample, len(pool)), replace=False)
    miss = {"n": 0, "fair": 0, "c1": 0, "decision": 0, "nogroup": 0}
    for i in pick:
        r = D.rows[i]
        tab = X.equip_table(m, D.t[i], items={r["item"]})
        final, L = D.finals[r["item"]][r["cell"]]
        g = tab.get(str(r["item"]), {}).get(EF.key_of(final, L))
        if g is None:
            miss["nogroup"] += 1
            continue
        p = EF.price(g, r["seller"], r["serial"])
        c1 = X.cheapest_other(m, i)
        if p is None or p["n"] != ns[i]:
            miss["n"] += 1
            continue
        miss["fair"] += abs(np.log10(p["fair"]) - P[i]) > 1e-9
        miss["c1"] += p["c1"] != c1
        # the tab's decision (review/equip_deviation.html) on the model's numbers against the buyer's
        f = 10 ** P[i]
        fu = min(f, c1) if c1 is not None and ns[i] < EF.CONS_N else f
        tab_buy = f >= EF.MIN_FAIR and r["price"] <= EF.share(fu) * fu
        buyer_buy = p["fair"] >= EF.MIN_FAIR and r["price"] <= p["bid"]
        miss["decision"] += tab_buy != buyer_buy
    print(f"{len(pick):,} copies of the last 24 h (of {len(pool):,} priced from 3+ identical sales): mismatches {miss}")
    assert bad == 0 and not any(miss.values()), "the buyer's equipment rule differs from the model"
    print("parity ok")


if __name__ == "__main__":
    main()
