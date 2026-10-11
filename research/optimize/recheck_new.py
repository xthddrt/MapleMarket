"""Out-of-sample recheck on the new snapshot: everything chosen on the old snapshot (central/research_s1.db) is
applied unchanged. Windows: new_only = after the old snapshot ended [OLD_END, T_END] (never seen by any choice: the
only out-of-sample window); new12 = the newest 12 h [T_END-0.5, T_END], which OVERLAPS the old selection window
(code review 2.10: 7.3 h of 12 h with the 17:04 snapshot), so it is not out of sample. Fills run to T_END in both.
OLD_END is the last scan of research_s1.db (it was a hardcoded, stale julian day). The output records its snapshot
(recheck_old_top25.csv.meta.json).
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import mm_paths  # noqa: E402
import store18_peritem as S  # noqa: E402
import strategy as ST  # noqa: E402

OLD_DB = ST.snapshot_db("research_s1.db")
OLD_END = mm_paths.last_scan_jd(OLD_DB)
OLD_LIST = os.path.join(HERE, "store18_peritem_items_s1.csv")   # MM_TAG=s1 MM_DB=<OLD_DB> store18_peritem.py
WIN = {"new12": (engine.T_START, engine.T_END), "new_only": (OLD_END, engine.T_END)}
LABEL = {"new12": "new12 (overlaps the old window)", "new_only": "new_only (out of sample)"}
CONF = {"A_current": dict(buy_rule="volume_depth", a=1.0, b=1.0, vol_frac=0.10, delay_min=30),
        "D_a1.5_cap100k": dict(buy_rule="threshold_only", a=1.5, b=0.5, cap=100_000, delay_min=30)}
A_KIND = ST.B_KIND               # chosen on the old snapshot (the same values as the Scalp b)
A_RUNS = tuple(sorted(set(ST.B_VALUES) | {1.5}))   # the per-kind values plus the a=1.5 reference
for a in A_RUNS:                 # for the per-kind rule and the store (delay 0, no cap: the store setting)
    CONF[f"store_a{a}"] = dict(S.BASE, a=a)
_d = None


def job(x):
    global _d
    c, w = x
    if _d is None:
        _d = engine.load_data(key_start=min(s for s, _ in WIN.values()))
    s, e = WIN[w]
    r = engine.run(_d, dict(CONF[c], buy_start=s, buy_end=e))
    keep = ["key", "name", "category", "group", "buys", "units_bought", "units_sold", "realized", "net_mark_le_cost", "leftover_cost", "mark_per_unit_end"]
    return c, w, r["items"][keep].rename(columns={"net_mark_le_cost": "J"}), r["buys"][["key", "lot_id", "t", "units", "price_each"]], r["fills"][["lot_id", "t_credit", "units", "pnl"]]


if __name__ == "__main__":
    if not engine.T_START < OLD_END < engine.T_END:
        sys.exit(f"the old snapshot's end {OLD_END:.6f} is not inside this snapshot's last 12 h")
    with ProcessPoolExecutor(4) as ex:
        R = {(c, w): (it, b, f) for c, w, it, b, f in ex.map(job, [(c, w) for c in CONF for w in WIN])}
    info = R[(f"store_a{A_RUNS[0]}", "new12")][0].set_index("key")[["name", "group"]]
    stack = S.stackable(info.index)
    kind = pd.Series(ST.kind_of(info.group.to_dict(), stack))
    ST.check_meta(OLD_LIST, OLD_END, OLD_DB)        # the list must come from the old snapshot (review 2.10)
    old = pd.read_csv(OLD_LIST, dtype={"key": str})
    old_top = set(old[old["rank"] <= 25].key)
    print(f"old snapshot ends {OLD_END:.6f}; new_only = the last {(engine.T_END - OLD_END) * 24:.1f} h")
    print(f"{'run':28s} {'window':32s} {'J':>10s} {'realized':>10s} {'buys':>5s} {'left cost':>10s}")
    for c in CONF:
        for w in WIN:
            it = R[(c, w)][0]
            print(f"{c:28s} {LABEL[w]:32s} {it.J.sum():>10,.0f} {it.realized.sum():>10,.0f} {int(it.buys.sum()):>5d} {it.leftover_cost.sum():>10,.0f}")
    for w in WIN:
        def cands(a_of):
            out = []
            for a in A_RUNS:
                it, b, f = R[(f"store_a{a}", w)]
                keys = {k for k, v in a_of.items() if v == a}
                bb = b[b.key.isin(keys)]
                ff = f[f.lot_id.isin(set(bb.lot_id))]
                out += S.candidates(bb, ff, dict(zip(it.key, it.mark_per_unit_end)), stack, engine.T_END)
            return out
        per_kind = {k: A_KIND[kind[k]] for k in kind.index}
        ck = cands(per_kind)
        unl = sum(x.J for x in ck)
        J_old, per_old = S.store_fcfs(ck, old_top)
        rk = S.rank_items(ck)
        J_new = max(S.store_fcfs(ck, {x[1] for x in rk[:k]})[0] for k in (18, 25, 40))
        c15 = cands({k: 1.5 for k in kind.index})
        J15 = S.store_fcfs(c15, old_top)[0]
        print(f"[{LABEL[w]}] per-kind a, unlimited slots J {unl:,.0f} | 18-slot store, OLD top-25 list: J {J_old:,.0f} "
              f"| re-ranked on this window (hindsight): J {J_new:,.0f} | a=1.5 with old list: J {J15:,.0f}")
        if w == "new12":
            o = old[old["rank"] <= 25][["rank", "key", "name", "kind", "J_in_store"]].rename(columns={"J_in_store": "J_old_12h"})
            o["J_new_store"] = o.key.map(per_old).fillna(0.0)
            itm = {a: R[(f"store_a{a}", w)][0].set_index("key") for a in ST.B_VALUES}
            o["J_new_unlimited"] = [itm[A_KIND[kind.get(k, "equip piece")]].J.get(k, 0.0) for k in o.key]
            out = os.path.join(HERE, "recheck_old_top25.csv")
            o.to_csv(out, index=False)
            ST.write_meta(out, old_end=OLD_END, windows=WIN, note="new12 overlaps the old selection window")
            pd.set_option("display.width", 200)
            print(o.round(0).to_string(index=False))
            print("new top 15 (re-ranked on new12):", [(info.name.get(x[1]), round(x[2])) for x in rk[:15]])
