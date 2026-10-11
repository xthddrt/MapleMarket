"""Calibrate the logit market-share fill model on real listings (see choice.py for beta).

For a real quote line L over [t1, t2]: each other-seller sale e of the item in scope, timed inside [t1, t2], is a
buyer arrival whose choice set held the sold listing, the other quotes covering e's window, and L. Under the logit,
L's expected items = sum_e q_e * s_e / (1 - s_e), s_e = w(L) / (w(L) + sum_{j in set_e} w(j)), w = p^-beta.
(For OUR hypothetical quote the expected items would be sum_e q_e * s_e: we are not in the observed sets.)
Prints predicted vs actual items and events by groups; beta fitted on the first 6 h of the test window only.
"""
import numpy as np
import pandas as pd

import book
import calibrate
import choice
import load

TOL = 0.25 / 24


def sale_sets(scope):
    ev = book.sale_events()
    ql = book.quote_lines()
    ql = ql[ql.q1.notna()].copy()
    ql["key"] = book.item_key(ql)
    S = ev[(ev.se >= load.T_TEST) & ev.kind.isin(["sold", "partial"]) & ev.category.isin(calibrate.FUNG)
           & ~calibrate.rechargeable(ev.item_id)].copy()
    S["mid"] = (S.sa + S.se) / 2
    by = {k: g for k, g in ql.groupby("key")}
    rec = []
    for r in S.itertuples():
        g = by.get(r.key)
        alts = np.array([])
        alt_ids = np.array([], dtype=object)
        if g is not None:
            m = (g.who.values != r.who) & (g.q1.values <= r.sa + TOL) & (g.q2.values >= r.se - TOL)
            if scope in ("room", "chan"):
                m &= g.channel.values == r.channel
            if scope == "room":
                m &= g.room.values == r.room
            alts = g.pe.values[m]
            alt_ids = (g.session_id.values[m].astype(np.int64) * 100 + g.position.values[m].astype(np.int64))
        rec.append(dict(key=r.key, mid=r.mid, sa=r.sa, se=r.se, pe=r.pe, q=r.quantity, who=r.who, channel=r.channel,
                        room=r.room, alts=alts, alt_ids=alt_ids))
    return pd.DataFrame(rec)


def run(scope="chan"):
    sets_early = [s for s in choice.choice_sets(scope)]
    # fit beta on sales whose window ends in the first 6 h only
    ev = book.sale_events()
    beta, *_ = choice.fit(sets_early)   # full-window fit, for reference
    tape = sale_sets(scope)
    early = tape[tape.se < load.T_TEST + 0.25]
    b_early, *_ = choice.fit([(r.pe, r.alts) for r in early.itertuples() if len(r.alts)])
    iv = pd.read_pickle(load.CACHE + "/calib.pkl")
    iv = iv[iv.t >= load.T_TEST + 0.25].copy()   # evaluate on the last 6 h
    tb = {k: x for k, x in tape.groupby("key")}
    pred = np.zeros(len(iv))
    K, T1, T2, PE, WHO, CH, RM = (iv[c].values for c in ("key", "t", "t2", "pe", "who", "channel", "room"))
    for i in range(len(iv)):
        x = tb.get(K[i])
        if x is None:
            continue
        m = (x.mid.values >= T1[i]) & (x.mid.values <= T2[i]) & (x.who.values != WHO[i])
        if scope in ("room", "chan"):
            m &= x.channel.values == CH[i]
        if scope == "room":
            m &= x.room.values == RM[i]
        tot = 0.0
        for r in x[m].itertuples():
            wl = PE[i] ** (-b_early)
            ws = r.pe ** (-b_early) + np.sum(r.alts ** (-b_early))
            # L itself may be among r.alts (it covered the window): don't count it twice
            s = wl / (wl + ws)
            tot += r.q * min(s / (1 - s), 50)
        pred[i] = min(tot, iv.quantity.values[i])
    iv["pred_items"] = pred
    return iv, beta, b_early


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    for scope in ("chan", "any"):
        iv, beta, b_early = run(scope)
        print(f"scope={scope} beta(full)={beta:.2f} beta(first 6h)={b_early:.2f} intervals(last 6h)={len(iv)}")
        for lab, m in (("all", np.ones(len(iv), bool)), ("cheapest in channel", iv.rank_chan == 1),
                       ("cheapest in market", iv.rank_any == 1), ("rel_fair<=0.85", iv.rel_fair <= 0.85),
                       ("rel_fair>1.5", iv.rel_fair > 1.5)):
            d = iv[m]
            print(f"   {lab:22s} n={m.sum():6d} pred items/actual = {d.pred_items.sum() / max(d.qty_sold.sum(), 1):.2f}"
                  f"  (pred {d.pred_items.sum():.0f}, actual {d.qty_sold.sum():.0f})")
