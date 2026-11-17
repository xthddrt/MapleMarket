# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Clean copies with an unusual roll: the scroller's bid (the roll as a head start on the ledger) against what was paid."""
from ledger import *
import collections, pickle
T, Q = std.load("sales"), std.load("quotes")
gp = std.groups(T)
B, u0, N, P = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.price
# the stat the market scrolls each item in most (sales and listed copies, whole data for now), and how much
n_items = len(T.ITEM["id"])
cnt = np.zeros((n_items, 16)); tot = np.zeros(n_items)
for X in (T, Q):
    np.add.at(tot, X.item_ix, 1)
    d = np.maximum(X.dom, 0)
    beyond = X.final[np.arange(X.n), d] > X.ITEM["roll_p95"][X.item_ix, d] + 0.5      # more than a clean roll gives: a scroll took
    m = np.isin(X.seg, (2, 3)) & (X.dom >= 0) & beyond
    np.add.at(cnt, (X.item_ix[m], X.dom[m]), 1)
main = np.where(cnt.sum(1) > 0, cnt.argmax(1), -1)
share_any, share_main = cnt.sum(1) / (tot + 10), cnt.max(1) / (tot + 10)
pickle.dump(dict(main=main, share_any=share_any, share_main=share_main), open("usage.pkl", "wb"))
g = 1.5
cl = gp["clean unusual"]
st = np.where(main[T.item_ix] >= 0, main[T.item_ix], np.nan).astype(float)
unit, c, p, a = family(T, st)
x = steps(T, st, unit, g)
m, G = level(B, u0, N, c, p, a, g)
Gb = np.nanmax(np.where(np.isfinite(G), G, -np.inf), 1)     # (reported only: the kind that sets the level is found below)
mk = ((B - u0)[:, None] + N[:, None] * c) / (G ** N[:, None] - 1)
kbest = np.nanargmin(np.where(np.isfinite(mk), mk, np.inf), 1)
Gk = G[np.arange(T.n), kbest]
M = m * Gk ** N                                              # what a clean copy's finished outcomes are worth together
full = (g ** x - 1) * M                                      # the scroller's value of the roll
prem = P - B
ok = cl & np.isfinite(full) & (x >= 0.1)
sa = share_any[T.item_ix]
print(f"clean copies with a roll worth 0.1+ steps in the stat the market scrolls the item in: {ok.sum()} sales")
print("paid premium (sold - clean) as a share of the scroller's value of the roll, by how much the market scrolls the item:")
print(f"   {'scrolled share':16s} {'sales':>6s} {'mesos':>6s}  median   25%-75%        weighted mean   | median sold / clean")
for lo, hi in ((0, 0.01), (0.01, 0.03), (0.03, 0.06), (0.06, 0.10), (0.10, 0.15), (0.15, 0.20), (0.20, 0.30), (0.30, 1.01)):
    k = ok & (sa >= lo) & (sa < hi)
    if k.sum() < 5: continue
    r = prem[k] / full[k]
    print(f"   {lo:.2f}-{hi:.2f}        {k.sum():6d} {P[k].sum() / P[ok].sum():6.1%}  {np.median(r):6.3f}   {np.percentile(r, 25):6.3f} - {np.percentile(r, 75):6.3f}   {prem[k].sum() / full[k].sum():6.3f}          | {np.median(P[k] / B[k]):6.2f}")
print("\nthe biggest items (by clean-unusual mesos): paid premium / scroller's value of the roll")
by = collections.defaultdict(list)
for i in np.where(ok)[0]: by[T.item_ix[i]].append(i)
for it, idx in sorted(by.items(), key=lambda kv: -P[kv[1]].sum())[:24]:
    idx = np.array(idx); r = prem[idx] / full[idx]
    print(f"   {T.ITEM['name'][it][:22]:22s} main {T.STATS[main[it]]:5s} share {share_any[it]:.2f}  n {len(idx):4d}  steps median {np.median(x[idx]):5.2f}  clean {np.median(B[idx]):>10,.0f}  M {np.median(M[idx]):>11,.0f}  paid/scroller {np.median(r):6.3f} ({np.percentile(r, 25):.2f}-{np.percentile(r, 75):.2f})  sold/clean {np.median(P[idx] / B[idx]):7.2f}")
