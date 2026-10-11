"""HINDSIGHT UPPER BOUND (code review 4.1), not a strategy result: strategy D under the owner's store constraint
(2026-10-10), with the store filled knowing every candidate's final J in advance. capital unlimited, but everything
we sell sits in one store of 18 slots. A stackable item takes 1 slot however many units we hold; each piece of
equipment or NX item takes its own slot. Bought units go straight into the store (no listing delay).

1. Run D on every item: threshold_only, a = 1.5, b = 0.5 (ask = lowest offer anywhere - 1, never below cost/0.97),
   no inventory cap, delay 0, C2_any fills.
2. Slot occupancy and J per candidate: research/optimize/strategy.candidates (the Scalp tab's rule).
3. Pick what goes in the store by J per slot-hour, best first, a candidate taken only if the store never goes over
   18 slots with it (store18_peritem.store): this uses each candidate's J and end time before they happen. The
   causal store (first come first served) is strategy.store_fcfs.

    .venv/bin/python research/optimize/store18.py
"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import engine  # noqa: E402
import store18_peritem as S  # noqa: E402
import strategy as ST  # noqa: E402

CFG = dict(buy_rule="threshold_only", a=1.5, b=0.5, cap=None, delay_min=0)


def main():
    data = engine.load_data()
    res = engine.run(data, CFG)
    items, buys, fills = res["items"], res["buys"], res["fills"]
    stack = ST.stackable(items.key)
    cands = ST.candidates(buys, fills, dict(zip(items.key, items.mark_per_unit_end)), stack, engine.T_END)
    C, occ = S.store(cands)
    name = dict(zip(items.key, items.name)); cat = dict(zip(items.key, items.category)); grp = dict(zip(items.key, items.group))
    g = C.groupby("key").agg(J_unconstrained=("J", "sum"), slot_hours=("slot_hours", "sum"), lots=("cid", "size"),
                             J_in_store=("J", lambda s: s[C.loc[s.index, "in_store"]].sum()),
                             lots_in_store=("in_store", "sum"), kind=("kind", "first"))
    g["J_per_slot_hour"] = g.J_unconstrained / g.slot_hours.clip(lower=ST.MIN_SLOT_H)
    g.insert(0, "name", g.index.map(name)); g.insert(1, "category", g.index.map(cat)); g.insert(2, "group", g.index.map(grp))
    g = g.sort_values("J_in_store", ascending=False)
    g.to_csv(os.path.join(HERE, "store18_items.csv"))
    print(f"HINDSIGHT upper bound. unconstrained D (no cap, delay 0): J {C.J.sum():,.0f} from {len(C)} candidates; "
          f"store of {ST.SLOTS} packed with hindsight: J {C[C.in_store].J.sum():,.0f} from {C.in_store.sum()} candidates "
          f"on {g[g.lots_in_store > 0].shape[0]} items; peak slots used {int(occ.max())}, mean {occ.mean():.1f}")
    pd.set_option("display.width", 200)
    print(g[g.J_in_store > 0].head(40).round(1).to_string())


if __name__ == "__main__":
    main()
