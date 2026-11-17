# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
import sys, importlib
from sim import *
name = sys.argv[1]
mod = importlib.import_module(name)
T = std.load("sales")
gp = std.groups(T)
par = mod.fit(T, np.ones(T.n, bool))
print({k: v for k, v in par.items() if k != "table"})
pred = mod.predict(T.blind(), par)
import cand_roll
roll = cand_roll.predict(T, cand_roll.fit(T, np.ones(T.n, bool)))
idm = np.isfinite(T.ref_ident)
print(f"{'on the copies with identical ones (ID)':42s} {'TARGET (identical median)':>28s} | {'today tree':>20s} | {'tree + roll table':>20s} | {name:>24s}")
for k in ("NC", "clean unusual", "finished", "slots left", "no points"):
    m = gp[k] & idm
    f = lambda p: "{pw:5.1f} / {eq:5.1f} / {med:5.1f}".format(**std.score(T, np.where(np.isfinite(p), p, T.b), m))
    print(f"  {k:14s} n {m.sum():5d} {T.price[m].sum() / T.price[gp['NC'] & idm].sum():5.0%} mesos   {f(T.ref_ident):>24s} | {f(T.F_tree):>20s} | {f(roll):>20s} | {f(pred):>24s}   lean {std.score(T, pred, m)['lean']:+5.1f}")
print("every NC copy (also those without identical ones):")
for k in ("NC", "GAP", "clean unusual", "finished", "slots left", "no points"):
    m = gp[k]
    f = lambda p: "{pw:5.1f} / {eq:5.1f} / {med:5.1f}".format(**std.score(T, np.where(np.isfinite(p), p, T.b), m))
    print(f"  {k:14s} n {m.sum():5d} {'':38s} | {f(T.F_tree):>20s} | {f(roll):>20s} | {f(pred):>24s}   lean {std.score(T, pred, m)['lean']:+5.1f}")
np.save(name + ".pred.npy", pred)
