"""The lots of flat_cost_all_kinds.py from the Fair tab's own export instead of fit_bid_scurve.load (no quote store, no
fair model: well under 1 GB): each traded item's sales, its offers (each once, when first seen) and the fair line's last
10-minute point before each offer, from <repo>/central/lean_v3_out/fair_web (built 2026-11-30 07:30). The owner's seven
Etc items are in.

    <repo>/.venv-research/bin/python lean_offers.py <repo> <cache dir> [<fair_web folder>]    -> <cache dir>/all_offers.pkl

shortcut: an offer here is a quote id (one slot of one shop session), so a shop opened again counts again; one at the same
price, bundle, channel and room within 24 h of the last is dropped as the same lot. Upgrade: fit_bid_scurve.load's
lineage ids (needs the quote store, 5 GB).
"""
import json, os, pickle, sqlite3, sys
import numpy as np, pandas as pd

repo, cache = os.path.abspath(sys.argv[1]), sys.argv[2]
sys.path[:0] = [repo]
import buy_rule as BR, trade_items            # noqa: E402
from fair_item import assemble                # noqa: E402
import unified as UF                          # noqa: E402

FW = sys.argv[3] if len(sys.argv) > 3 else os.path.join(repo, "central", "lean_v3_out", "fair_web")
DAY_MS, CAP = 86_400_000, 0.80
JD = lambda ms: np.asarray(ms, float) / DAY_MS + 2440587.5
db = sqlite3.connect(f"file:{repo}/central/central.db?mode=ro", uri=True)
traded = trade_items.tradeable_ids(db, etc=True)
untradable = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
stack = dict(db.execute("SELECT item_id, stack_limit FROM game_items"))
parts, lines, dropped = [], {}, 0
for iid in sorted(set(traded) - untradable):
    if not os.path.exists(os.path.join(FW, "item", f"{iid}.json")):
        continue
    s = assemble(FW, str(iid))
    sales = sorted((r[0], r[3], r[4]) for r in s["sales"] if r[3] and r[4])
    line = [(r[0], r[1]) for r in s["fair"] if r[1]]
    if UF.DIR: line = UF.line(iid) or []      # (UNIFIED: the unified fair's line, the champion of 2026-12-01)
    if len(sales) < BR.MIN_SALES or not line:
        continue
    ts, sp, sn = (np.array(c, float) for c in zip(*sales))
    ft, fv = (np.array(c, float) for c in zip(*line))
    last, off = {}, []
    for t0, t1, pe, n, b, ch, rm in sorted(s["quotes"], key=lambda r: r[0]):
        k = (pe, b, ch, rm); p = last.get(k)
        last[k] = max(p or 0, t1 if t1 is not None else float("inf"))
        if p is not None and t0 - p < DAY_MS:
            dropped += 1
            continue
        off.append((t0, pe, n))
    stk = iid // 10000 not in (207, 233) and (stack.get(iid) or 1) > 1
    key = str(iid)
    lines[key] = (JD(ft), fv)          # (the fair line, for the resale a lot is judged by)
    parts.append(pd.DataFrame({"key": key, "t": JD(ts[BR.MIN_SALES:]), "lp": np.log10(sp[BR.MIN_SALES:]), "units": sn[BR.MIN_SALES:],
                               "src": "sale", "fair": np.nan, "stk": stk}))
    if off:
        ot, op, on = (np.array(c, float) for c in zip(*off))
        i = np.searchsorted(ft, ot, "right") - 1
        f = np.where(i >= 0, fv[np.maximum(i, 0)], np.nan)
        ok = np.isfinite(f) & (np.searchsorted(ts, ot, "left") >= BR.MIN_SALES) & (on > 0) & (op > 0) & (op <= CAP * f)
        parts.append(pd.DataFrame({"key": key, "t": JD(ot[ok]), "lp": np.log10(op[ok]), "units": on[ok], "src": "offer",
                                   "fair": np.log10(f[ok]), "stk": stk}))
d = pd.concat(parts, ignore_index=True)
table = json.load(open(os.path.join(FW, "items.json")))
t_end = float(JD(table["meta"]["snapshot_ms"]))
first = {str(r["key"]): r.get("first_seen") for r in table["items"]}      # (buy_rule.trigger_fair's cut of a new NX item)
assert len(d) and d.t.max() <= t_end + 1e-6 and (d.src == "offer").sum() > 0, "no lots, or lots after the export's end"
os.makedirs(cache, exist_ok=True)
pickle.dump({"d": d, "t_end": t_end, "lines": lines, "first": first, "first_ms": table["meta"]["first_ms"]}, open(os.path.join(cache, "all_offers.pkl"), "wb"))
print(f"{d.key.nunique()} items, {(d.src == 'sale').sum():,} sales, {(d.src == 'offer').sum():,} offers at or under 0.80 x fair "
      f"({dropped:,} repeats of a lot dropped), to julian day {t_end:.2f}")
