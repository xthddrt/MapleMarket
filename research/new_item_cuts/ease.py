"""Scrolls and Etc refitted with the slow part easing to 0 by 5 days: a x 0.5^(h/h1) + b x 0.5^(h/h2) x (1 - (h/120)^k)."""
import json, numpy as np
import fit2 as F
f2 = json.load(open('fit2.json'))
for g in ('Scroll', 'Etc'):
    pts = F.item_steps(F.G[g]); S = F.med_steps(pts)
    H = np.array([x[0] for x in S]); Y = np.clip([x[1] for x in S], 0, None); W = np.array([x[2] for x in S], float)
    best = None
    for h1 in (1, 1.5, 2, 3, 4, 5, 6, 8):
        for h2 in (12, 16, 24, 36, 48, 72, 96, 120, None):
            for k in (2, 3, 4, 6, 8):
                u = 0.5 ** (H / h1); v = (0.5 ** (H / h2) if h2 else 1) * np.where(H < 120, 1 - (np.minimum(H, 120) / 120) ** k, 0)
                M = np.stack([u, v], 1) * np.sqrt(W)[:, None]
                ab = np.clip(np.linalg.lstsq(M, Y * np.sqrt(W), rcond=None)[0], 0, 0.9)
                e = float((W * (ab[0] * u + ab[1] * v - Y) ** 2).sum())
                if best is None or e < best[0]:
                    best = (e, round(float(ab[0]), 2), h1, round(float(ab[1]), 2), h2, k)
    _, a, h1, b, h2, k = best
    cut = lambda h, a=a, h1=h1, b=b, h2=h2, k=k: np.where(np.asarray(h, float) < 120, a * 0.5 ** (np.asarray(h, float) / h1) + b * (0.5 ** (np.asarray(h, float) / h2) if h2 else 1) * (1 - (np.minimum(np.asarray(h, float), 120) / 120) ** k), 0)
    old = lambda h, t=f2[g]['two']: F.cut2(h, *t)
    for nm, c in (('now', old), ('eased', cut)):
        n, w, paid, prof, lost = F.replay(F.G[g], c)
        hr = c(np.arange(0, 122.0)); mv = np.max(np.abs(np.diff(hr[6:]))) * 100
        print(f'{g} {nm:6s} miss {F.rmse(pts, c):.1f}; off at 0/6/12/24/48/72/96/110/119 h: ' + ' '.join(f'{float(c(x)) * 100:.1f}' for x in (0, 6, 12, 24, 48, 72, 96, 110, 119.9)) +
              f'; most in an hour after 6 h {mv:.2f}; replay profit {prof / 1e6:+.2f}M, losing {n - w}')
    print(f'   eased = {a} halving every {h1} h + {b} ' + (f'halving every {h2} h' if h2 else 'held') + f' x (1 - (h/120)^{k})')
