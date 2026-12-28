# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
from common import *
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT (the tree for every copy)", F)
Ea = points(D)
c1 = (D.seg == 1) & np.isfinite(Ea) & np.isfinite(X.b)
for g in (1.2, 1.3, 1.4, 1.5, 1.6, 1.8):
    Fn = F.copy(); Fn[c1] = X.b[c1] + Ea[c1] * math.log10(g)
    show(f"clean unusual: B x {g}^points (dearest-family steps)", Fn)
for g in (1.3, 1.5):
    Fn = F.copy(); Fn[c1] = np.minimum(F[c1], X.b[c1] + Ea[c1] * math.log10(g))
    show(f"clean unusual, min(tree, B x {g}^points)", Fn)
    Fn = F.copy()
    Fn[c1] = X.b[c1] + Ea[c1] * math.log10(g); Fn[c1 & (Ea < 0)] = np.maximum(F, X.b + Ea * math.log10(g))[c1 & (Ea < 0)]
    show(f"   B x {g}^points; below normal: max(tree, that)", Fn)
np.save(S + "/Ea.npy", Ea)
