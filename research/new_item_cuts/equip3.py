"""Equipment's cut, smooth and gone by 5 days without a step: a fast part plus a slow part that ends at 0 at 120 h
    B: a x 0.5^(h/h1) + b x (1 - h/120)            (the slow part fades in a straight line)
    D: a x 0.5^(h/h1) + b x (1 - (h/120)^k)        (the slow part holds, then eases to 0 by 5 days)
nearest the step medians (weighted by items), against the steps (zero.json) and no cut."""
import json, numpy as np
import fit2 as F
import zero as Z

items = F.G['Equipment']
pts = F.item_steps(items)
S = F.med_steps(pts)
H = np.array([x[0] for x in S]); Y = np.clip([x[1] for x in S], 0, None); W = np.array([x[2] for x in S], float)
fam = {'B': lambda h, k: np.clip(1 - h / 120, 0, None), 'D': lambda h, k: np.where(h < 120, 1 - (np.minimum(h, 120) / 120) ** k, 0)}
best = {}
for f, slow in fam.items():
    for h1 in np.arange(0.5, 8.01, 0.25):
        for k in ((1,) if f == 'B' else (1.5, 2, 3, 4, 5, 6, 8)):
            u, v = 0.5 ** (H / h1), slow(H, k)
            M = np.stack([u, v], 1) * np.sqrt(W)[:, None]
            ab = np.clip(np.linalg.lstsq(M, Y * np.sqrt(W), rcond=None)[0], 0, 0.9)
            e = float((W * (ab[0] * u + ab[1] * v - Y) ** 2).sum())
            if f not in best or e < best[f][0]:
                best[f] = (e, ab[0], h1, ab[1], k)
hh = np.arange(0, 168, 1 / 12)
for f, (e, a, h1, b, k) in best.items():
    cut = lambda h, a=a, h1=h1, b=b, k=k, f=f: np.where(np.asarray(h, float) < 120, a * 0.5 ** (np.asarray(h, float) / h1) + b * fam[f](np.asarray(h, float), k), 0)
    n, w, paid, prof, lost = F.replay(items, cut)
    c = cut(hh); step = np.max(np.abs(np.diff(c[::12]))) * 100   # (the most it moves in an hour)
    late = np.max(np.abs(np.diff(c[(hh >= 6)][::12]))) * 100
    print(f'{f}: {a * 100:.0f}% halving every {h1:g} h + {b * 100:.1f}% ' + ('fading in a line' if f == 'B' else f'x (1 - (h/120)^{k:g})') +
          f'; miss {F.rmse(pts, cut):.1f} pts; off at 0/2/4/6/12/24/48/72/96/110/119 h: ' +
          ' '.join(f'{float(cut(x)) * 100:.1f}' for x in (0, 2, 4, 6, 12, 24, 48, 72, 96, 110, 119.9)) +
          f'\n   most in an hour: {step:.1f} pts (after 6 h: {late:.2f}); replay 7 days: buys {n}, profit {prof / 1e6:+.1f}M, losing {n - w}, lost {lost / 1e6:.2f}M')
    best[f] = [float(a), float(h1), float(b), float(k)]
z = json.load(open('zero.json'))['Equipment']['shape']['fit']
for nm, f in (('steps (now on main)', Z.step_fn(z)), ('no cut', lambda h: 0.0)):
    n, w, paid, prof, lost = F.replay(items, f)
    print(f'{nm}: miss {F.rmse(pts, f) if nm != "no cut" else 12.5:.1f}; replay buys {n}, profit {prof / 1e6:+.1f}M, losing {n - w}, lost {lost / 1e6:.2f}M')
json.dump(best, open('equip3.json', 'w'))
