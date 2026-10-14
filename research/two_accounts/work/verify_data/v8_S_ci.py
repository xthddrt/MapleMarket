"""Bootstrap (over clock hours) 90% interval for S = deals per hour with 2 PCs / with 1 PC, all traded vs P2-qualifying."""
from common import *
H = pd.read_pickle('v4_hours.pkl')
d = pd.read_pickle('v4_deals.pkl')
H['p2_242'] = d.groupby('hour').p2mac.sum().reindex(H.index, fill_value=0)
h1, h2 = H[H.n == 1], H[H.n == 2]
rng = np.random.default_rng(0)
for col in ('all', 'p2', 'p2_242'):
    b = [h2[col].sample(len(h2), replace=True, random_state=rng.integers(1e9)).mean() /
         max(h1[col].sample(len(h1), replace=True, random_state=rng.integers(1e9)).mean(), 1e-9) for _ in range(4000)]
    print(f'{col}: S = {h2[col].mean() / h1[col].mean():.2f}  90% {np.quantile(b, 0.05):.2f}-{np.quantile(b, 0.95):.2f}  '
          f'(1 PC: {len(h1)} h, {int(h1[col].sum())} deals; 2 PCs: {len(h2)} h, {int(h2[col].sum())} deals)')
# P2's own claim: k scales with S^0.6
for S in (1.3, 1.48, 1.72, 2.0, 2.4):
    print(f'S {S}: k at 1M = {0.175 * S ** 0.6:.3f}')
