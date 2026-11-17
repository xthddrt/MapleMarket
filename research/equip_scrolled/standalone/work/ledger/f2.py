# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from ledger import *
import collections
T = std.load("sales")
gp = std.groups(T)
st = T.tree_stat
unit, c, p, a = family(T, st)
B, u0, N, P = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.price
fin = gp["finished"] & np.isfinite(st)
idm = fin & np.isfinite(T.ref_ident)
def led(g=1.5, u=None, top=False, gw=None):
    u = u0 if u is None else u
    gg = np.where(T.weapon, gw, g) if gw else np.full(T.n, g)
    out = np.full(T.n, np.nan)
    for gv in set(gg[fin]):
        k = fin & (gg == gv)
        E = steps(T, st, unit, gv)
        m, G = level(B, u, N, c, p, a, gv)
        w = W(E, u, m, gv)
        if top:
            Et = 2 * N
            w = np.where(E > Et, u + m * (gv ** Et - 1) + (E - Et) * m * gv ** (Et - 1) * (gv - 1), w)
        out[k] = np.log10(w[k])
    return out
def show(name, pred):
    a_, b_ = std.score(T, pred, fin), std.score(T, pred, idm)
    print(f"  {name:62s} all finished pw {a_['pw']:5.1f} eq {a_['eq']:5.1f} typ {a_['med']:5.1f} lean {a_['lean']:+5.1f} | with identical: pw {b_['pw']:5.1f} eq {b_['eq']:5.1f} typ {b_['med']:5.1f} lean {b_['lean']:+5.1f}")
show("TARGET", np.where(idm, T.ref_ident, np.nan))
show("today's tree", T.F_tree)
base = led()
show("ledger g 1.5, plain value by type", base)
show("  + linear above the perfect copy", led(top=True))
uw = np.where(T.weapon, 0.5 * B, u0)
show("  weapons' plain value 0.5 x clean", led(u=uw))
show("  weapons' plain value 0.3 x clean", led(u=np.where(T.weapon, 0.3 * B, u0)))
for g, gw in ((1.5, 1.4), (1.6, 1.5), (1.6, 1.4), (1.55, 1.45)):
    show(f"  growth armor {g} / weapons {gw}, weapons' plain 0.5", led(g=g, u=uw, gw=gw))
pred = led(u=uw)
res = T.y - pred
err = np.where(idm, P * np.abs(res), 0)
by = collections.defaultdict(list)
for i in np.where(idm)[0]: by[(T.item_ix[i], int(st[i]))].append(i)
print("\nfinished copies with identical ones: where the ledger's weighted error is")
print(f"  {'item':24s} {'stat':5s} {'n':>4s} {'mesos':>6s} {'of error':>8s} {'miss':>7s} {'(target)':>8s} {'lean':>7s}")
for (it, s), idx in sorted(by.items(), key=lambda kv: -err[kv[1]].sum())[:18]:
    idx = np.array(idx); mk = np.isin(np.arange(T.n), idx)
    sc, tg = std.score(T, pred, mk), std.score(T, T.ref_ident, mk)
    print(f"  {T.ITEM['name'][it][:24]:24s} {T.STATS[s]:5s} {len(idx):4d} {P[idx].sum() / P[idm].sum():6.1%} {err[idx].sum() / err.sum():8.1%} {sc['pw']:6.1f}% {tg['pw']:7.1f}% {sc['lean']:+6.1f}%")
