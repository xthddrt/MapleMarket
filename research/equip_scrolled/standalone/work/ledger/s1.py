# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
"""Copies with slots left: what is paid for the open slots, against the tree's continuation value (one scroll kind,
the level from that same fair bet) and the ledger's closed form."""
from ledger import *
import os, pickle
T = std.load("sales")
gp = std.groups(T)
if not os.path.exists("tree_one.pkl"):
    pickle.dump(std.tree(T, mixed=False), open("tree_one.pkl", "wb"))
t1 = pickle.load(open("tree_one.pkl", "rb"))
W1, V1 = 10 ** t1["W"], 10 ** t1["V"]
P = T.price
s3 = gp["slots left"] & np.isfinite(t1["W"])
idm = s3 & np.isfinite(T.ref_ident)
def show(name, pred, extra=""):
    a_, b_ = std.score(T, pred, s3), std.score(T, pred, idm)
    print(f"  {name:60s} all slots-left pw {a_['pw']:5.1f} eq {a_['eq']:5.1f} typ {a_['med']:5.1f} lean {a_['lean']:+6.1f} | with identical: pw {b_['pw']:5.1f} eq {b_['eq']:5.1f} typ {b_['med']:5.1f} lean {b_['lean']:+6.1f} {extra}")
show("TARGET: identical copies", T.ref_ident)
show("today's tree (best scroll each step, lam 1)", T.F_tree)
show("as it is: today's tree's finished value W", T.tree_W)
for lam in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
    show(f"one-kind tree, W + {lam} (V - W)", np.log10(W1 + lam * (V1 - W1)))
m = T.tree_m; Wm, Vm = 10 ** T.tree_W, 10 ** T.F_tree
for lam in (0.6, 0.8):
    show(f"today's tree, W + {lam} (V - W)", np.log10(Wm + lam * (Vm - Wm)))
# what share of the upside is paid, by the state of the copy
up = (P - W1) / np.maximum(V1 - W1, 1)
E, L, N = t1["E"], T.L, T.N
frac = E / (2 * N)
print("\npaid share of the one-kind tree's upside, (sold - W) / (V - W): median [sales]; rows: points so far / perfect; columns: slots left")
print("   " + " " * 22 + "".join(f"{'L=%d' % l:>16s}" for l in (1, 2, 3, 4)) + f"{'L>=5':>16s}")
for lo, hi in ((-9, 0), (0, 0.1), (0.1, 0.2), (0.2, 0.35), (0.35, 0.5), (0.5, 9)):
    line = f"   points {lo:5.2f}..{hi:4.2f}    "
    for l0, l1 in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 99)):
        k = s3 & (frac >= lo) & (frac < hi) & (L >= l0) & (L <= l1) & (V1 - W1 > 0.02 * W1)
        line += f"{np.median(up[k]):8.2f} [{k.sum():3d}]  " if k.sum() >= 5 else " " * 16
    print(line)
print("\nthe same as sold / W (the copy as it is) and V / W:")
for lo, hi in ((-9, 0), (0, 0.1), (0.1, 0.2), (0.2, 0.35), (0.35, 0.5), (0.5, 9)):
    line = f"   points {lo:5.2f}..{hi:4.2f}    "
    for l0, l1 in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 99)):
        k = s3 & (frac >= lo) & (frac < hi) & (L >= l0) & (L <= l1)
        line += f"{np.median(P[k] / W1[k]):5.2f} /{np.median(V1[k] / W1[k]):5.2f} [{k.sum():3d}] " if k.sum() >= 5 else " " * 18
    print(line)
used = N - L
print("\nby slots used so far: sold / W, V / W, sold / today's tree:")
for u in (1, 2, 3, 4, 5, 6):
    k = s3 & (used == u) if u < 6 else s3 & (used >= 6)
    if k.sum() >= 5: print(f"   used {u}{'+' if u == 6 else ' '}: n {k.sum():4d}  mesos {P[k].sum() / P[s3].sum():5.1%}  sold/W {np.median(P[k] / W1[k]):5.2f}  V/W {np.median(V1[k] / W1[k]):5.2f}  sold/tree {np.median(P[k] / 10 ** T.F_tree[k]):5.2f}")
std.worst(T, np.log10(W1 + 0.6 * (V1 - W1)), s3, 14)
