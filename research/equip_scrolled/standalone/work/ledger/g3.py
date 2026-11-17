# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Clean rolls: the roll's value as (g^x - 1) x what the item's scrolled copies on the market are typically worth."""
from ledger import *
import collections, pickle
T, Q = std.load("sales"), std.load("quotes")
gp = std.groups(T)
g = 1.5
u = pickle.load(open("usage.pkl", "rb")); main = u["main"]
n_items = len(T.ITEM["id"])
Wsum = collections.defaultdict(list)
tot = np.zeros(n_items)
for X in (T, Q):
    np.add.at(tot, X.item_ix, 1)
    B, u0, N = 10 ** X.b, 10 ** X.u0_type, X.N.astype(float)
    st = np.where(X.dom >= 0, X.dom, np.nan).astype(float)
    unit, c, p, a = family(X, st)
    E = steps(X, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    w = W(E, u0, m, g)
    d = np.maximum(X.dom, 0)
    beyond = X.final[np.arange(X.n), d] > X.ITEM["roll_p95"][X.item_ix, d] + 0.5
    k = np.isin(X.seg, (2, 3)) & (X.dom >= 0) & beyond & np.isfinite(w) & (X.dom == main[X.item_ix])
    for i in np.where(k)[0]:
        Wsum[X.item_ix[i]].append(w[i])
Mi = np.full(n_items, np.nan); Mmean = np.full(n_items, np.nan); ntrue = np.zeros(n_items)
for it, v in Wsum.items():
    Mi[it], Mmean[it], ntrue[it] = np.median(v), np.mean(v), len(v)
pickle.dump(dict(Mi=Mi, Mmean=Mmean, ntrue=ntrue, tot=tot), open("mitem.pkl", "wb"))
B, u0, N, P = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.price
st = np.where(main[T.item_ix] >= 0, main[T.item_ix], np.nan).astype(float)
unit, c, p, a = family(T, st)
x = steps(T, st, unit, g)
m, G = level(B, u0, N, c, p, a, g)
mk = ((B - u0)[:, None] + N[:, None] * c) / (G ** N[:, None] - 1)
kb = np.argmin(np.where(np.isfinite(mk), mk, np.inf), 1)
M = m * G[np.arange(T.n), kb] ** N
cl = gp["clean unusual"] & np.isfinite(x) & (x >= 0.1)
prem = P - B
share = (ntrue / (tot + 10))[T.item_ix]
by = collections.defaultdict(list)
for i in np.where(cl & (ntrue[T.item_ix] >= 3))[0]: by[T.item_ix[i]].append(i)
print("paid premium against three yardsticks, per item (clean copies with a positive roll in the stat the market scrolls it in)")
print(f"  {'item':24s} {'n':>4s} {'share':>5s} {'steps':>5s} {'sold/clean':>10s} | paid / [(g^x-1) x ledger M] | paid / [(g^x-1) x median finished value] | x mean | the item's scrolled copies: median value, mean, ledger M")
rows = []
for it, idx in sorted(by.items(), key=lambda kv: -P[kv[1]].sum())[:34]:
    idx = np.array(idx); h = g ** x[idx] - 1
    r1, r2, r3 = np.median(prem[idx] / (h * M[idx])), np.median(prem[idx] / (h * Mi[it])), np.median(prem[idx] / (h * Mmean[it]))
    rows.append((r1, r2, r3, P[idx].sum()))
    print(f"  {T.ITEM['name'][it][:24]:24s} {len(idx):4d} {share[idx[0]]:5.2f} {np.median(x[idx]):5.2f} {np.median(P[idx] / B[idx]):10.2f} | {r1:8.3f} | {r2:8.3f} | {r3:8.3f} | {Mi[it]:>11,.0f} {Mmean[it]:>11,.0f} {np.median(M[idx]):>11,.0f}")
r = np.log10(np.maximum(np.array(rows)[:, :3], 1e-3)); w = np.array(rows)[:, 3]
for j, nm in enumerate(("ledger M", "median finished value", "mean finished value")):
    print(f"  spread of the per-item ratio (16-84%, log10) with {nm}: {(np.percentile(r[:, j], 84) - np.percentile(r[:, j], 16)) / 2:.2f}; median ratio {10 ** np.median(r[:, j]):.2f}; weighted median {10 ** wmedian(r[:, j], w):.2f}")
