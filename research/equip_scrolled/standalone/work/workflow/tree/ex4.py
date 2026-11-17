# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import time, tl, numpy as np, std, pickle
T = std.load("sales"); g = std.groups(T); pct = std.pct
mask = g["NC"]
idx = np.where(mask)[0]
rows = tl.rows_of(T, idx)
cfg = {"mix": (True, "best"), "one": (False, "best"), "li": (True, "li"), "li1": (False, "li")}
F = {}
t0 = time.time()
for name, (mixed, tier) in cfg.items():
    F[name] = tl.fund(rows, mixed=mixed, tier=tier).solve(1.5)
    print(name, "solved", round(time.time() - t0, 1), flush=True)
own = {n: (f.m.copy(), tl.out_of(T, idx, f)) for n, f in F.items()}
def level_from(src, dst):
    """m of src's pairs mapped to dst's pairs by (row, family); own m where src has no such pair."""
    d = {(i, nm): m for i, nm, m in zip(F[src].ri, F[src].names, own[src][0])}
    return np.array([d.get((i, nm), m) for i, nm, m in zip(F[dst].ri, F[dst].names, own[dst][0])])
out = {}
for lev in cfg:
    for cont in cfg:
        if lev == cont:
            out[(lev, cont)] = own[lev][1]
        else:
            f = F[cont].solve(1.5, level=level_from(lev, cont))
            out[(lev, cont)] = tl.out_of(T, idx, f)
        print("level", lev, "cont", cont, round(time.time() - t0, 1), flush=True)
pickle.dump(out, open("ex4_out.pkl", "wb"))
print("\nprice-weighted miss / median miss / pw lean / median lean; NC = with clean-unusual included")
for (lev, cont), o in out.items():
    line = f"level {lev:4s} cont {cont:4s} "
    for seg in ("NC", "clean unusual", "finished", "slots left", "no points"):
        s = std.score(T, o["fair"], g[seg])
        line += f"| {seg[:9]:9s} {s['pw']:5.1f} {s['med']:5.1f} {s['lean']:+6.1f} {s['lean_med']:+6.1f} "
    print(line)
