"""At each timed sale, which cheaper quotes for the same item were concurrently available, by scope?

For a sale with window [sa, se] (it happened at an unknown time in it) at price-per-item p_s in (channel c, room r):
a quote line Q (another seller, same item key) with certain alive interval [q1, q2] (first .. last scan it was seen
unsold in its session) is
  - 'covering'   if q1 <= sa + TOL and q2 >= se - TOL: it was certainly on sale the whole window, so at the sale;
  - 'overlapping' if q1 <= se and q2 >= sa: it was seen unsold at some point of the window.
Scopes: same room (same channel and room), same channel (any room), anywhere.
Cheaper: Q.pe <= p_s * (1 - theta).

Writes cache/concurrency.pkl: one row per sale, with the cheapest covering/overlapping ask per scope, the counts, and
the available quantity of cheaper covering quotes (lower bound: the quantity at Q's last unsold sighting).
"""
import numpy as np
import pandas as pd

import book
import load

TOL = 0.25 / 24   # 15 minutes: the other shops of a room are read within a minute or two of each other


def run(sales_mask=None):
    ev = book.sale_events()
    ql = book.quote_lines()
    ql = ql[ql.q1.notna()].copy()        # lines seen unsold at least once
    ql["key"] = book.item_key(ql)
    ql["avail"] = ql["qty_q2"].fillna(ql["bundle_size"])   # items left at its last unsold sighting
    if sales_mask is None:
        sales_mask = (ev.se >= load.T_TEST) & ev.sa.notna()
    S = ev[sales_mask].copy()
    by_key = {k: g for k, g in ql.groupby("key")}
    out = []
    for r in S.itertuples(index=False):
        g = by_key.get(r.key)
        row = {"sale_id": r.sale_id}
        if g is None:
            out.append(row)
            continue
        other = g.who.values != r.who
        cover = other & (g.q1.values <= r.sa + TOL) & (g.q2.values >= r.se - TOL)
        overlap = other & (g.q1.values <= r.se) & (g.q2.values >= r.sa)
        same_ch = g.channel.values == r.channel
        same_rm = same_ch & (g.room.values == r.room)
        pe = g.pe.values
        avail = g.avail.values
        for scope, m in (("room", same_rm), ("chan", same_ch), ("any", np.ones(len(g), bool))):
            for kind, k in (("cov", cover), ("ovl", overlap)):
                mm = m & k
                row[f"n_{kind}_{scope}"] = int(mm.sum())
                row[f"min_{kind}_{scope}"] = pe[mm].min() if mm.any() else np.nan
                for th, lab in ((0.0, "c0"), (0.05, "c5"), (0.2, "c20")):
                    cheaper = mm & (pe < r.pe * (1 - th) - 1e-9)
                    row[f"{lab}_{kind}_{scope}"] = int(cheaper.sum())
                    if kind == "cov" and lab == "c0":
                        row[f"availq_cheaper_cov_{scope}"] = float(avail[cheaper].sum())
                # rank of the sale price among the concurrent asks (+ itself): 1 = cheapest
                row[f"rank_{kind}_{scope}"] = 1 + int((mm & (pe < r.pe - 1e-9)).sum())
        out.append(row)
    res = pd.DataFrame(out)
    res = S.merge(res, on="sale_id", how="left")
    return res


if __name__ == "__main__":
    res = run()
    res.to_pickle(load.CACHE + "/concurrency.pkl")
    print(len(res))
