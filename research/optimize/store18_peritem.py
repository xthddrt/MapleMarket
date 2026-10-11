"""Strategy D with a per-item discount a, under the 18-slot store (owner, 2026-10-10).

D = threshold_only buying at price <= fair*10^(-a*sigma), ask = lowest offer anywhere - 1 (never below cost/0.97),
b = 0.5, no inventory cap (capital unlimited), no listing delay, C2_any fills. Store: 18 slots; a stackable item
takes 1 slot while held, each piece of equipment / NX item its own slot.

Choosing a per item overfits easily (per-item choices fell apart out of sample before), so a is chosen three ways
and each is scored on the half it was NOT chosen on (choose on the first 6 h -> score the last 6 h, and back):
  global : one a for everything
  tier   : one a per kind (stackable / equipment piece / NX piece)
  item   : each item's own best a, but only where the same a beats the tier's a in BOTH halves (else the tier's)
The chosen rule is then fitted on the full window and run through the 18-slot store; the store's list size is
chosen on the same out-of-sample halves (code review 1.2: it was the best size on the full window, hindsight).
A first-half run is scored on the first half only (horizon_end = its end; review 1.11: it used to sell and be marked
with the second half's sales). J = realized after the 3% fee + min(0, conservative mark - cost) for units held at
the run's end. Stackable, store candidates and the causal store: research/optimize/strategy.py (one place; the names
stay importable from here: research/optimize/sell_curve.py reads stackable()).

    .venv/bin/python research/optimize/store18_peritem.py
    (MM_TAG=s1 MM_DB=central/research_s1.db: the old snapshot's list, store18_peritem_items_s1.csv, which
    recheck_new.py applies; every output records its snapshot in <csv>.meta.json, strategy.write_meta)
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
import strategy as ST  # noqa: E402
from strategy import (HOUR, MIN_SLOT_H, SLOTS, candidates, kind_of, rank_items, stackable,  # noqa: E402,F401
                      store_fcfs)

A_GRID = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
BASE = dict(buy_rule="threshold_only", b=0.5, cap=None, delay_min=0)
T0, T1 = engine.T_START, engine.T_END
PERIODS = {"full": (T0, T1), "h1": (T0, T0 + 0.25), "h2": (T0 + 0.25, T1)}
K_GRID = (10, 18, 25, 40, 60, 100, 1000)
_data = None


def _run(args):
    global _data
    a, p = args
    if _data is None:
        _data = engine.load_data()
    s, e = PERIODS[p]
    res = engine.run(_data, dict(BASE, a=a, buy_start=s, buy_end=e, horizon_end=e))
    keep = ["key", "name", "category", "group", "buys", "units_bought", "units_sold", "realized", "net_mark_le_cost",
            "mark_per_unit_end"]
    out = dict(items=res["items"][keep].rename(columns={"net_mark_le_cost": "J"}))
    out["buys"] = res["buys"][["key", "lot_id", "t", "units", "price_each"]]
    out["fills"] = res["fills"][["lot_id", "t_credit", "units", "pnl"]]
    return a, p, out


def store(cands, slots=SLOTS):
    """HINDSIGHT UPPER BOUND, never a forecast: packs the candidates with the best J per slot-hour first, knowing
    every candidate's J and end in advance (code review 4.1). The causal store is strategy.store_fcfs."""
    grid = np.arange(T0, T1 + 1e-9, 5 / 1440)
    occ = np.zeros(len(grid))
    rows = [dict(kind=c.kind, key=c.key, cid=c.cid, J=c.J, iv=c.iv, slot_hours=sum(b - a for a, b in c.iv) / HOUR)
            for c in cands]
    C = pd.DataFrame(rows)
    C["J_per_slot_hour"] = C.J / C.slot_hours.clip(lower=MIN_SLOT_H)
    C = C.sort_values("J_per_slot_hour", ascending=False)
    taken = []
    for c in C.itertuples():
        if c.J <= 0:
            continue
        m = np.zeros(len(grid), bool)
        for a, b in c.iv:
            m |= (grid >= a) & (grid < b)
        if (occ[m] + 1 > slots).any():
            continue
        occ[m] += 1
        taken.append(c.cid)
    C["in_store"] = C.cid.isin(taken)
    return C, occ


def main():
    jobs = [(a, p) for a in A_GRID for p in PERIODS]
    with ProcessPoolExecutor(4) as ex:
        R = {(a, p): o for a, p, o in ex.map(_run, jobs)}
    J = pd.concat([R[(a, p)]["items"].assign(a=a, period=p) for a, p in R], ignore_index=True)
    info = J.drop_duplicates("key").set_index("key")[["name", "category", "group"]]
    stack = stackable(info.index)
    info["kind"] = pd.Series(kind_of(info.group.to_dict(), stack))
    P = J.pivot_table(index="key", columns=["period", "a"], values="J", aggfunc="sum").fillna(0.0)
    kind = info.kind.reindex(P.index)

    def choose(per, how):
        X = P[per]
        if how == "global":
            return pd.Series(X.sum().idxmax(), index=P.index)
        tier = X.groupby(kind).transform("sum").idxmax(axis=1)
        if how == "tier":
            return tier
        return tier   # 'item' handled below (needs both halves)

    def score(per, a_of):
        return sum(P.loc[k, (per, a_of[k])] for k in P.index)

    print("out-of-sample J (choose on one half, score on the other; both directions summed):")
    res = {}
    for how in ("global", "tier"):
        res[how] = score("h2", choose("h1", how)) + score("h1", choose("h2", how))
    # item: an item's own a only where it beats the tier's a in both halves of its TRAINING data is not possible
    # with one half, so: choose the item's best a on one half; keep it only if that a also beats the tier a on
    # the same half by > 10% (a margin, not a second look at the test half); score on the other half
    def item_rule(per):
        tier = choose(per, "tier")
        X = P[per]
        best = X.idxmax(axis=1)
        gain = X.max(axis=1) - np.array([X.loc[k, tier[k]] for k in X.index])
        base = np.array([abs(X.loc[k, tier[k]]) for k in X.index])
        return pd.Series(np.where(gain > 0.10 * np.maximum(base, 1000), best, tier), index=X.index)
    res["item (margin rule)"] = score("h2", item_rule("h1")) + score("h1", item_rule("h2"))
    res["item (raw best)"] = score("h2", P["h1"].idxmax(axis=1)) + score("h1", P["h2"].idxmax(axis=1))
    for a in A_GRID:
        res[f"fixed a={a}"] = P[("h1", a)].sum() + P[("h2", a)].sum()
    for k, v in sorted(res.items(), key=lambda x: -x[1]):
        print(f"  {k:22s} {v:>12,.0f}")
    print("tier choice on full:", P["full"].groupby(kind).sum().idxmax(axis=1).to_dict())
    print(P["full"].groupby(kind).sum().round(0).to_string())

    # the final rule on the full window, then the store
    best_how = max(("global", "tier", "item (margin rule)"), key=lambda h: res[h])
    a_full = item_rule("full") if best_how.startswith("item") else choose("full", best_how)
    print(f"chosen rule: {best_how}")
    def cands_for(period, a_of):
        out = []
        for a in A_GRID:
            o = R[(a, period)]
            keys = set(a_of[a_of == a].index)
            b = o["buys"][o["buys"].key.isin(keys)]
            f = o["fills"][o["fills"].lot_id.isin(set(b.lot_id))]
            out += candidates(b, f, dict(zip(o["items"].key, o["items"].mark_per_unit_end)), stack, PERIODS[period][1])
        return out
    # out of sample: rank items and pick the list size on one half, run the store on the other
    print("18-slot store, item list ranked on one half, store run on the other (both directions):")
    oos = {}
    for k in K_GRID:
        tot = 0.0
        for tr, te in (("h1", "h2"), ("h2", "h1")):
            a_tr = choose(tr, "tier")
            top = {key for _, key, _, _ in rank_items(cands_for(tr, a_tr))[:k]}
            tot += store_fcfs(cands_for(te, a_tr), top)[0]
        oos[k] = tot
        print(f"  top {k:>4} items: J {tot:>10,.0f}")
    # the list size chosen out of sample (above), the list itself ranked on the full window
    best_k = max(K_GRID, key=lambda k: oos[k])
    cf = cands_for("full", a_full)
    rk = rank_items(cf)
    allowed = {x[1] for x in rk[:best_k]}
    J_store, per = store_fcfs(cf, allowed)
    g = pd.DataFrame([dict(key=key, J_per_slot_hour=r, J_unlimited_slots=J, slot_hours=h) for r, key, J, h in rk])
    g = g.set_index("key").join(info).assign(a=a_full, J_in_store=pd.Series(per))
    g["rank"] = range(1, len(g) + 1)
    out = os.path.join(HERE, "store18_peritem_items" + ("_" + mm_paths.TAG if mm_paths.TAG else "") + ".csv")
    g.to_csv(out)
    ST.write_meta(out, periods=PERIODS, best_k=best_k, note="the list and J_in_store are on the full window (hindsight)")
    print(f"full window: unlimited slots J {sum(x[2] for x in rk):,.0f}; 18-slot store with the top {best_k} items "
          f"(size chosen out of sample; the list and this J are on the same full window: hindsight): J {J_store:,.0f}")
    pd.set_option("display.width", 220)
    print(g.head(40)[["rank", "name", "kind", "a", "J_per_slot_hour", "slot_hours", "J_unlimited_slots", "J_in_store"]]
          .round(1).to_string())
    a15 = pd.Series(1.5, index=P.index)
    c15 = cands_for("full", a15)
    print(f"reference, a=1.5 for every item, same store rule and list size: "
          f"J {store_fcfs(c15, {x[1] for x in rank_items(c15)[:best_k]})[0]:,.0f}")


if __name__ == "__main__":
    main()
