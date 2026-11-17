# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from sim import *
import collections, cand_ledger1 as cl
T = std.load("sales")
gp = std.groups(T)
pred = np.load("cand_ledger.pred.npy")
par = cl.fit(T, np.ones(T.n, bool)); P_ = cl.parts(T)
m = gp["clean unusual"] & np.isfinite(T.ref_ident)
res = T.y - pred
err = np.where(m, T.price * np.abs(res), 0)
by = collections.defaultdict(list)
for i in np.where(m)[0]: by[T.item_ix[i]].append(i)
print(f"clean unusual copies with identical ones: where the ledger's weighted error is (total = 100%); target on the same rows in brackets")
print(f"  {'item':24s} {'n':>5s} {'mesos':>6s} {'of error':>8s}  {'miss pw':>8s} {'(target)':>9s} {'lean':>7s}  share  w    typical: sold/clean, formula/clean, wearer/clean, scroller/clean")
w = np.clip((P_["share"] - par["s_lo"]) / (par["s_hi"] - par["s_lo"]), 0, 1)
roll = np.where(T.weapon[:, None], par["table"][True][None, :], par["table"][False][None, :])
wearer = (T.x * roll).sum(1)
scroller = np.log10(np.maximum(1 + w * par["theta"] * np.where(np.isfinite(P_["head"]), P_["head"], 0) / P_["B"], 1e-9))
for it, idx in sorted(by.items(), key=lambda kv: -err[kv[1]].sum())[:26]:
    idx = np.array(idx)
    s, t = std.score(T, pred, np.isin(np.arange(T.n), idx)), std.score(T, T.ref_ident, np.isin(np.arange(T.n), idx))
    print(f"  {T.ITEM['name'][it][:24]:24s} {len(idx):5d} {T.price[idx].sum() / T.price[m].sum():6.1%} {err[idx].sum() / err.sum():8.1%}  {s['pw']:7.1f}% {t['pw']:8.1f}% {s['lean']:+6.1f}%  {np.median(P_['share'][idx]):.2f} {np.median(w[idx]):.2f}   "
          f"{10 ** np.median((T.y - T.b)[idx]):7.2f} {10 ** np.median((pred - T.b)[idx]):7.2f} {10 ** np.median(wearer[idx]):6.2f} {10 ** np.median(scroller[idx]):7.2f}")
print("\nWork Gloves, Black Napoleon, Emerald Earrings: by roll (the commonest): n, sold / clean, formula / clean, steps in the main stat")
st = cl.usage(T)[2]
for name in ("Work Gloves", "Black Napoleon", "Emerald Earrings", "Steel Slain", "Fairy Wand", "Pan Lid"):
    idx = np.where(m & (T.name == name))[0]
    c = collections.Counter(std.diff(T, i) for i in idx)
    for d, n in c.most_common(6):
        k = np.array([i for i in idx if std.diff(T, i) == d])
        print(f"   {name[:16]:16s} {d[:30]:30s} n {n:4d}  sold/clean {10 ** np.median((T.y - T.b)[k]):8.2f}  formula/clean {10 ** np.median((pred - T.b)[k]):8.2f}  main {T.STATS[int(np.median(st[k]))] if np.median(st[k]) >= 0 else '-':5s} share {np.median(P_['share'][k]):.2f}")
