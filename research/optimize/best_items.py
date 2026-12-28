"""Best items to scalp with one 18-slot store, from the old 12 h (the snapshot central/research_s1.db) and the new 12 h
(the current snapshot). Strategy: D with a per-kind discount a (stackable 0.5, NX piece 0.5, equipment piece 0.75:
strategy.B_KIND as it was then), b = 0.5, ask = lowest offer anywhere - 1 (never below cost/0.97), no cap, no delay
(store18_peritem.BASE). Stackable and the store: research/optimize/strategy.py.
  MM_DB=central/research_s1.db MM_TAG=s1 python best_items.py old     -> items_old12.csv (+ .meta.json)
  python best_items.py new                                            -> items_new12.csv + ranking test
The windows come from the named snapshots (code review 2.10): OLD_END = the last scan of research_s1.db; "new" refuses an
items_old12.csv made on another snapshot. Out of sample is only new_only = [OLD_END, T_END] (never seen by the old run).
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import mm_paths  # noqa: E402
import store18_peritem as S  # noqa: E402
import strategy as ST  # noqa: E402

A_KIND = ST.B_KIND                     # the per-kind discount chosen earlier (the same values as the Scalp b)
OLD_DB = ST.snapshot_db("research_s1.db")
OLD_END = mm_paths.last_scan_jd(OLD_DB)
_d = None


def job(x):
    global _d
    a, s, e, ks = x
    if _d is None:
        _d = engine.load_data(key_start=ks)
    r = engine.run(_d, dict(S.BASE, a=a, buy_start=s, buy_end=e))
    return a, (s, e), r["items"][["key", "name", "group", "buys", "units_bought", "units_sold", "realized", "net_mark_le_cost", "mark_per_unit_end"]], \
        r["buys"][["key", "lot_id", "t", "units", "price_each"]], r["fills"][["lot_id", "t_credit", "units", "pnl"]]


def window_cands(R, win, kind, stack, t_end=None):
    out = []
    for a in sorted(set(A_KIND.values())):
        it, b, f = R[(a, win)]
        keys = {k for k, v in kind.items() if A_KIND[v] == a}
        bb = b[b.key.isin(keys)]
        ff = f[f.lot_id.isin(set(bb.lot_id))]
        out += S.candidates(bb, ff, dict(zip(it.key, it.mark_per_unit_end)), stack, engine.T_END if t_end is None else t_end)
    return out


def item_table(cands, info):
    t = pd.DataFrame([dict(key=k, J=v[0], slot_hours=v[1], entries=v[2]) for k, v in ST.item_stats(cands).items()]).set_index("key")
    t["J_per_slot_hour"] = t.J / t.slot_hours.clip(lower=ST.MIN_SLOT_H)
    return t.join(info)


def run_windows(wins):
    ks = min(s for s, _ in wins.values())
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(job, [(a, *wins[w], ks) for a in sorted(set(A_KIND.values())) for w in wins]))
    return {(a, next(k for k, v in wins.items() if v == se)): (it, b, f) for a, se, it, b, f in res}


if __name__ == "__main__":
    mode = sys.argv[1]
    on_old = os.path.realpath(mm_paths.DB) == os.path.realpath(OLD_DB)
    if (mode == "old") != on_old:
        sys.exit(f"mode {mode} runs on {'MM_DB=' + OLD_DB if mode == 'old' else 'the new snapshot'}, not {mm_paths.DB}")
    wins = {"w12": (engine.T_START, engine.T_END)}
    if mode == "new":
        wins["new_only"] = (OLD_END, engine.T_END)
    R = run_windows(wins)
    it0 = R[(0.5, "w12")][0].set_index("key")
    stack = ST.stackable(it0.index)
    kind = ST.kind_of(it0.group.to_dict(), stack)
    info = pd.DataFrame({"name": it0.name, "kind": pd.Series(kind)})
    t = item_table(window_cands(R, "w12", kind, stack), info)
    out = os.path.join(HERE, f"items_{mode}12.csv")
    t.to_csv(out)
    ST.write_meta(out, windows=wins)
    print(f"{mode}: {len(t)} items traded, J {t.J.sum():,.0f}")
    if mode == "new":
        # which ranking (made on the OLD 12 h) picks the best store list for the unseen new-only hours?
        old_csv = os.path.join(HERE, "items_old12.csv")
        ST.check_meta(old_csv, OLD_END, OLD_DB)
        old = pd.read_csv(old_csv, dtype={"key": str}).set_index("key")
        old = old[old.J > 0]
        c_new = window_cands(R, "new_only", kind, stack)
        rules = {
            "profit per slot-hour": old.J_per_slot_hour,
            "total profit": old.J,
            "dual: per slot-hour, total >= 10k": old.J_per_slot_hour.where(old.J >= 10_000),
            "dual: per slot-hour, total >= 20k": old.J_per_slot_hour.where(old.J >= 20_000),
            "dual: geometric mean": np.sqrt(old.J * old.J_per_slot_hour),
        }
        print(f"18-slot store on the new-only {(engine.T_END - OLD_END) * 24:.1f} h (out of sample), list ranked on the "
              f"old 12 h (J):")
        for name, score in rules.items():
            order = score.dropna().sort_values(ascending=False).index.tolist()
            best = {k: S.store_fcfs(c_new, set(order[:k]))[0] for k in (10, 18, 25, 40)}
            print(f"  {name:36s} " + "  ".join(f"top{k}: {v:>8,.0f}" for k, v in best.items()))
