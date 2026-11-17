# Archived working script (2026-11-17): paths made relative to the repo; see work/README.md. Not maintained.
import os, sys
_e = os.path.abspath(__file__)
while os.path.basename(_e) != "equip_scrolled":
    _e = os.path.dirname(_e)
sys.path.insert(0, os.path.join(_e, "standalone"))
_W = os.environ.get("MM_WORK", os.path.dirname(os.path.abspath(__file__)))     # where this script's .pkl / .npy files are
from ledger import *
import collections
T, Q = std.load("sales"), std.load("quotes")
V = vectors(T, Q)
gp = std.groups(T)
st = T.tree_stat
unit, c, p, a = family(T, st)
B, u0, N, L, P = 10 ** T.b, 10 ** T.u0_type, T.N.astype(float), T.L.astype(float), T.price
fin = gp["finished"] & np.isfinite(st)
idm = fin & np.isfinite(T.ref_ident)
def show(name, pred, m1=fin, m2=idm):
    a_, b_ = std.score(T, pred, m1), std.score(T, pred, m2)
    print(f"  {name:66s} all finished pw {a_['pw']:5.1f} typ {a_['med']:5.1f} lean {a_['lean']:+5.1f} | with identical: pw {b_['pw']:5.1f} eq {b_['eq']:5.1f} typ {b_['med']:5.1f} lean {b_['lean']:+5.1f}")
show("TARGET: identical copies' own price", T.ref_ident, idm, idm)
show("today's tree", T.F_tree)
for g in (1.4, 1.5, 1.6):
    E = steps(T, st, unit, g)
    m, G = level(B, u0, N, c, p, a, g)
    show(f"ledger, growth {g}, plain value by type", np.log10(W(E, u0, m, g)))
    for k in (0.5,):
        m2, _ = level(B, k * B, N, c, p, a, g)
        show(f"ledger, growth {g}, plain value {k} x clean", np.log10(W(E, k * B, m2, g)))
# the level against the measured one, per item and stat
g = 1.5
E = steps(T, st, unit, g); m, G = level(B, u0, N, c, p, a, g)
imp = np.where(fin & (P > u0) & (E >= 0.5), (P - u0) / (g ** E - 1), np.nan)
by = collections.defaultdict(list)
for i in np.where(np.isfinite(imp))[0]: by[(T.item_ix[i], int(st[i]))].append(i)
rows = []
for (it, s), idx in by.items():
    idx = np.array(idx)
    if len(idx) >= 3:
        rows.append((P[idx].sum(), T.ITEM["name"][it], T.STATS[s], T.ITEM["level"][it], np.median(B[idx]), len(idx), np.median(imp[idx]), np.median(m[idx]), np.median(T.tree_m[idx]),
                     np.median(T.share_scr_stat[idx]), np.median(T.share_scr[idx]), np.median(N[idx])))
tot = sum(r[0] for r in rows)
print(f"\nmeasured level / the ledger's level, per item and stat with 3+ finished sales ({len(rows)}; by mesos)")
print(f"  {'item':24s} {'stat':5s} lvl {'clean':>10s} {'n':>4s} {'mesos':>6s} {'measured':>10s} {'ledger':>10s} {'ratio':>6s} {'tree':>6s}  scrolled share: this stat / any")
for r in sorted(rows, key=lambda r: -r[0])[:40]:
    print(f"  {r[1][:24]:24s} {r[2]:5s} {r[3]:3d} {r[4]:10,.0f} {r[5]:4d} {r[0] / tot:6.1%} {r[6]:10,.0f} {r[7]:10,.0f} {r[6] / r[7]:6.2f} {r[6] / r[8]:6.2f}   {r[9]:.2f} / {r[10]:.2f}")
lr = np.array([np.log10(r[6] / r[7]) for r in rows]); w = np.array([r[0] for r in rows]); sh = np.array([r[9] for r in rows]); sa = np.array([r[10] for r in rows])
print(f"\nall {len(rows)}: weighted median ratio {10 ** wmedian(lr, w):.2f}; by the item's scrolled share in that stat:")
for lo, hi in ((0, 0.01), (0.01, 0.03), (0.03, 0.06), (0.06, 0.12), (0.12, 0.25), (0.25, 1.01)):
    k = (sh >= lo) & (sh < hi)
    if k.sum(): print(f"   share {lo:.2f}-{hi:.2f}: {k.sum():3d} item-stats, {w[k].sum() / w.sum():5.1%} of mesos, measured / ledger: median {10 ** np.median(lr[k]):.2f}, weighted median {10 ** wmedian(lr[k], w[k]):.2f}, spread (16-84%) x{10 ** ((np.percentile(lr[k], 84) - np.percentile(lr[k], 16)) / 2):.2f}")
