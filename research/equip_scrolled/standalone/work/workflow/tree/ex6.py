# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import pickle, tl, numpy as np, std, collections
T = std.load("sales"); g = std.groups(T); pct = std.pct
out = pickle.load(open("ex4_out.pkl", "rb"))
F = T.F_tree; res = T.y - F
cu = g["clean unusual"]
def show(name, k=14):
    mk = cu & (T.name == name)
    cells = collections.defaultdict(list)
    for i in np.where(mk)[0]:
        cells[std.diff(T, i)].append(i)
    it = T.item_ix[np.where(mk)[0][0]]
    typ = T.ITEM["typ"][it]
    print(f"== {name}: {T.type[np.where(mk)[0][0]]} lv {T.ITEM['level'][it]} slots {T.ITEM['slots'][it]} normal: " + ", ".join(f"{s} {typ[j]:g} [{T.ITEM['roll_min'][it][j]:g}..{T.ITEM['roll_max'][it][j]:g}]" for j, s in enumerate(T.STATS) if typ[j] or T.ITEM['roll_max'][it][j]))
    for d, ii in sorted(cells.items(), key=lambda kv: -T.price[kv[1]].sum())[:k]:
        ii = np.array(ii)
        print(f"     {d[:34]:34s} n {len(ii):3d} sold med {np.median(T.price[ii]):>11,.0f} = {np.median(T.price[ii] / 10 ** T.b[ii]):7.2f} x clean; tree {np.median(10 ** F[ii]):>11,.0f}; E {np.median(T.tree_E[ii]):5.2f} in {T.STATS[int(T.tree_stat[ii[0]])]}; E_dearest {np.median(T.E_dearest[ii]):5.2f}; scr {np.median(T.share_scr[ii]):.2f} scr_stat {np.median(T.share_scr_stat[ii]):.2f}; ppp dom {np.median(T.ppp[ii, max(T.dom[ii[0]], 0)]):,.0f}; unit_price {np.median(T.unit_price[ii]):,.0f}")
for nm in ("Work Gloves", "Steel Slain", "Black Napoleon", "Emerald Earrings", "Korean Fan", "Pan Lid", "Dark Shadow Pants", "Blue Starlight", "Red Whip", "Steel Fingerless Gloves", "Triangular Zamadar"):
    if (cu & (T.name == nm)).any():
        show(nm)
