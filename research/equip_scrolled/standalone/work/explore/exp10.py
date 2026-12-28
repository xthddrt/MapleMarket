# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
from roll import *
import time
print("columns: segs = clean normal, clean unusual, finished, slots left, no points (price-weighted miss)")
show("KEPT", F)
FA = rolled(F)
show("A: roll table on clean copies (stat scrolled < 5%)", FA)
# rule 2 with neighbours of the same kind only (clean with clean, scrolled with scrolled)
kind = np.isin(D.seg, (0, 1))
nb0 = X.nb
X.nb = {i: e[kind[e] == kind[i]] for i, e in nb0.items()}
show("A + rule 2: nearby sales of the same kind only", FA)
for n0 in (3,):
    show(f"A + same kind, n0 {n0}", FA, n0)
X.nb = nb0
t0 = time.time()
for anchor in (None, "one kind (the best single one)"):
    for r in (1.4, 1.5, 1.6):
        for lam in (0.6, 0.8, 1.0):
            Fv = rolled(X.formula(r, lam, anchor=anchor))
            for n0 in (1, 3):
                show(f"A, {'best scroll each step' if anchor is None else 'level: best single kind'} r {r} lam {lam} n0 {n0}", Fv, n0)
print(round(time.time() - t0), "s")
