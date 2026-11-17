# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
G = pickle.load(open(S + "/rgrid.pkl", "rb")); G.update(pickle.load(open(S + "/rgrid2.pkl", "rb")))
RS = sorted(r for r, top in G if top == "linear")
g0 = pickle.load(open(S + "/diag.pkl", "rb")); E = g0["E"]
grp = pickle.load(open(S + "/rbest.pkl", "rb"))["grp"].copy()
grp[np.isin(grp, ("STR", "DEX", "INT", "LUK"))] = "main stat"
grp[np.isin(grp, ("CR", "CD"))] = "crit"
names = ["WATK", "MATK", "main stat", "crit", "ACC", "SPD", "WDEF"]
BINS = [(0.5, 2.5), (2.5, 4.5), (4.5, 6.5), (6.5, 8.5), (8.5, 10.5), (10.5, 12.5), (12.5, 16.5), (16.5, 99)]
lab = ["1-2", "3-4", "5-6", "7-8", "9-10", "11-12", "13-16", "17+"]
fin = (D.seg == 2) & D.real & np.isfinite(F)
N = np.array([r["N"] for r in D.rows])
# 1. model-free: the same item, finished copies with different points: what one more step multiplies the price by
print("1. REAL PRICES: finished copies of the same item, what one more step multiplies the price by (pairs of point levels up to 3 steps apart) [pairs]")
print(f"   {'steps':10s}" + "".join(f"{l:>14s}" for l in lab))
by = collections.defaultdict(list)
for i in np.where(fin)[0]:
    by[(D.rows[i]["item"], grp[i])].append(i)
slopes = collections.defaultdict(list)
for (item, g), idx in by.items():
    lv = collections.defaultdict(list)
    for i in idx: lv[int(round(E[i]))].append(D.y[i])
    ks = sorted(lv)
    for a in range(len(ks)):
        for b in range(a + 1, len(ks)):
            if ks[b] - ks[a] <= 3 and ks[a] >= 1:
                mid = (ks[a] + ks[b]) / 2
                s = (np.median(lv[ks[b]]) - np.median(lv[ks[a]])) / (ks[b] - ks[a])
                slopes[(g, mid)].append((s, min(len(lv[ks[a]]), len(lv[ks[b]]))))
for g in names:
    line = f"   {g:10s}"
    for lo, hi in BINS:
        v = [x for (gg, mid), xs in slopes.items() if gg == g and lo <= mid < hi for x in xs]
        if len(v) >= 4:
            s, w = np.array(v).T
            line += f"  x{10 ** cells.wmedian(s, w):4.2f} [{len(v):3d}]"
        else:
            line += " " * 14
    print(line)
# 2. the formula: which r fits each cell (finished copies, the formula alone): least price-weighted miss; and the r where it stops leaning
print("\n2. THE FORMULA: the r with the least miss in each cell (finished copies) / the r where the formula neither leans high nor low [sales]")
print(f"   {'steps':10s}" + "".join(f"{l:>18s}" for l in lab))
for g in names:
    line = f"   {g:10s}"
    for lo, hi in BINS:
        m = fin & (grp == g) & (E >= lo) & (E < hi)
        if m.sum() >= 8:
            best = min(RS, key=lambda r: D.score(G[(r, "linear")], m)[1])
            flat = min(RS, key=lambda r: abs(np.median((D.y - G[(r, "linear")])[m])))
            line += f"  {best:4.2f} /{flat:5.2f} [{m.sum():3d}]"
        else:
            line += " " * 18
    print(line)
print("\n3. the same by share of the perfect 60% copy (points / 2 per slot)")
FB = [(0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01), (1.01, 9)]
print(f"   {'share':10s}" + "".join(f"{'%d-%d%%' % (a * 100, min(b, 1.5) * 100):>18s}" for a, b in FB))
frac = E / (2 * N)
for g in names:
    line = f"   {g:10s}"
    for lo, hi in FB:
        m = fin & (grp == g) & (frac >= lo) & (frac < hi) & (E >= 0.5)
        if m.sum() >= 8:
            best = min(RS, key=lambda r: D.score(G[(r, "linear")], m)[1])
            flat = min(RS, key=lambda r: abs(np.median((D.y - G[(r, "linear")])[m])))
            line += f"  {best:4.2f} /{flat:5.2f} [{m.sum():3d}]"
        else:
            line += " " * 18
    print(line)
pickle.dump(dict(slopes=dict(slopes)), open(S + "/slopes.pkl", "wb"))
