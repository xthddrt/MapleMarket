"""Which items the ask's hold (A within S / 1.5 .. S x 1.5) helps (owner, 2026-12-01: "why did we include it in the first
place. which items benefitted the most from that. was it a tradable item?"). Today's fair (Sa, 0.5 / 0.5, 1+ ask) with and
without the hold, on every sale with 3+ before it: per item, the mesos the miss shrank by (sum of mesos x (|miss without|
- |miss with|), shown as meso-weighted % points of that item's sales), and by kind.

    <repo>/.venv-research/bin/python hold_benefit.py <outdir with parts.pkl> <equipment parts folder> <repo>
"""
import pickle, sqlite3, sys
import numpy as np
import score as SC

B = np.log10(1.5)
COLS = ("S5", "Sa", "n", "A", "k5", "A5", "ka", "Aa", "St2", "St4", "Sr7", "St1", "L1", "L3", "Sp05", "Sp1", "Sp2")


def fairs(S, A, n):
    A = np.nan_to_num(A); return (np.where(n >= 1, 0.5 * S + 0.5 * np.clip(A, S - B, S + B), S), np.where(n >= 1, 0.5 * S + 0.5 * A, S))


if __name__ == "__main__":
    out, eqdir, repo = sys.argv[1:4]
    sys.path[:0] = [repo]
    import trade_items
    db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True); names = dict(db.execute("SELECT item_id, name FROM game_items"))
    traded = trade_items.buy_ids(db)
    rows = []   # (item, kind, n sales, mesos, saved mesos-weighted |miss| with, without)
    parts = pickle.load(open(f"{out}/parts.pkl", "rb"))
    for item, d in parts.items():
        g = d["group"]
        if g == "other equipment": continue
        ts = d["ts"]; i = np.arange(len(ts)) >= 3; j = np.searchsorted(d["tk"], ts, "left") - 1; i &= j >= 0
        if not i.any(): continue
        P = d["P"][j[i]].astype(float); fw, fo = fairs(P[:, 1], P[:, 3], P[:, 2]); y, w = d["lp"][i], d["mesos"][i]
        rows.append((item, g, int(i.sum()), float(w.sum()), float((w * np.abs(fw - y)).sum()), float((w * np.abs(fo - y)).sum())))
    E = pickle.load(open(f"{eqdir}/parts_equip.pkl", "rb")); R, ec = E["R"], E["cols"]; col = lambda k: R[:, ec.index(k)]
    fw, fo = fairs(col("copy_Sa"), col("copy_A"), col("copy_n")); y, w, it = col("y"), col("mesos"), col("item").astype(int)
    for item in np.unique(it):
        m = it == item
        rows.append((int(item), "equipment", int(m.sum()), float(w[m].sum()), float((w[m] * np.abs(fw[m] - y[m])).sum()), float((w[m] * np.abs(fo[m] - y[m])).sum())))
    pc = lambda x: 100 * (10 ** x - 1)
    print("by kind: miss with the hold / without | items it helped / hurt")
    for g in sorted({r[1] for r in rows}):
        R_ = [r for r in rows if r[1] == g]; W = sum(r[3] for r in R_)
        print(f"  {g:16s} {pc(sum(r[4] for r in R_) / W):6.2f}% / {pc(sum(r[5] for r in R_) / W):6.2f}% | {sum(r[5] > r[4] + 1e-9 for r in R_)} / {sum(r[4] > r[5] + 1e-9 for r in R_)} of {len(R_)}")
    tr = lambda r: ("traded" if r[0] in traded else "not traded") if r[1] != "equipment" else "traded (equipment)"
    for lab, key in (("helped most (mesos of miss saved)", lambda r: r[4] - r[5]), ("hurt most", lambda r: r[5] - r[4])):
        print(f"\n{lab}: item | kind | sales | miss with / without (its own sales, by mesos) | miss mesos saved")
        for r in sorted(rows, key=key)[:15]:
            print(f"  {names.get(r[0], r[0])[:44]:44s} {r[0]:8d} | {r[1]:15s} {tr(r):18s} | {r[2]:6,} | {pc(r[4] / r[3]):7.1f}% / {pc(r[5] / r[3]):9.1f}% | {(r[5] - r[4]) / 1e6:+9.2f}M")
    g = [r for r in rows if r[0] == 2041013 or "Gloves Accuracy Scroll: Intermediate" == names.get(r[0])]
    for r in g: print(f"\nGloves Accuracy Scroll: Intermediate {r[0]}: miss {pc(r[4] / r[3]):.1f}% with, {pc(r[5] / r[3]):.1f}% without, {r[2]} sales")
