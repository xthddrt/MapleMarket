# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from roll import *
domstat = ft["domstat"]
types = np.array([r["type"] for r in D.rows], object)
scr = np.isin(D.seg, (2, 3)) & D.real
tot = collections.Counter(types[D.real]); cnt = collections.Counter(zip(types[scr], domstat[scr]))
tshare = np.array([cnt.get((t, s), 0) / tot[t] for t, s in zip(types, domstat)])
print("share of each type's sales that are scrolled in a stat (top and bottom):")
allp = sorted(((c / tot[t], t, s, c) for (t, s), c in cnt.items()), reverse=True)
print("  most: " + ", ".join(f"{t} {s} {v:.1%}" for v, t, s, c in allp[:14]))
print("  WDEF: " + ", ".join(f"{t} {v:.1%} ({c})" for v, t, s, c in allp if s == "WDEF"))
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT", F)
FA = rolled(F)
show("A: roll table on clean copies (stat scrolled < 5%)", FA)
tb = table(c1 & (shs < 0.05))
low = V0 + apply(tb, np.isin(D.seg, (2, 3)))
for s in (0.005, 0.01, 0.02, 0.05):
    for wt in (0.5, 1.0):
        Fn = FA.copy(); m = np.isin(D.seg, (2, 3)) & (tshare < s) & np.isfinite(low) & np.isfinite(FA) & (low < FA)
        Fn[m] = wt * low[m] + (1 - wt) * FA[m]
        show(f"A + scrolled copies, type scrolled in the stat < {s:.1%}: {'middle' if wt == 0.5 else 'roll table'} [{m.sum()}]", Fn)
    for wt in (0.5,):
        Fn = FA.copy(); m = np.isin(D.seg, (2, 3)) & (shs < s) & np.isfinite(low) & np.isfinite(FA) & (low < FA) & np.isin(domstat, ("WDEF", "MDEF", "HP", "MP", "EVA", "JMP"))
        Fn[m] = wt * low[m] + (1 - wt) * FA[m]
        show(f"   item scrolled in the stat < {s:.1%}, DEF/HP/MP/EVA/JMP only: middle [{m.sum()}]", Fn)
