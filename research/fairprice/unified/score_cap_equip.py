"""The 10th-percentile-ask cap on equipment copies only (owner, 2026-12-02: "Yes, equipment only"; score_cap.py had it for
every item). Equipment sales (identical copies, the copy itself left out of its own fair): today's fair against the same
capped at the 10th-percentile ask, by mesos, by price tier, item by item and sale by sale; the whole market with only
equipment capped. stall4's parts.

    <repo>/.venv-research/bin/python score_cap_equip.py <outdir with eq/parts_equip.pkl> [<score_cap_raw.txt>]
"""
import pickle, sys
import numpy as np

out = sys.argv[1]
E = pickle.load(open(f"{out}/eq/parts_equip.pkl", "rb")); R, ec = E["R"], E["cols"]; col = lambda k: R[:, ec.index(k)]
S, A, n, y, w, item, t = col("copy_Sa"), col("copy_A"), col("copy_n"), col("y"), col("mesos"), col("item").astype(int), col("t")
An = np.nan_to_num(A)
today = np.where((n >= 1) & (np.abs(An - S) <= np.log10(5)), 0.5 * S + 0.5 * An, S)
cap = np.where(n >= 1, np.minimum(today, An), today)
pc = lambda x: 100 * (10 ** x - 1)
def err(f, m=None):
    m = np.ones(len(y), bool) if m is None else m
    e = f[m] - y[m]; return pc((w[m] * np.abs(e)).sum() / w[m].sum()), pc((w[m] * e).sum() / w[m].sum())
ch = np.abs(cap - today) > 1e-9; c = np.abs(cap - y) < np.abs(today - y) - 1e-9; fa = np.abs(cap - y) > np.abs(today - y) + 1e-9
print(f"equipment sales {len(y):,}; the cap changes {ch.mean():.1%} of them: closer {int(c.sum()):,}, farther {int(fa.sum()):,}")
mid = np.median(t)
for lab, f in (("today", today), ("capped", cap)):
    print(f"  {lab:7s} miss by mesos {err(f)[0]:.2f}% (bias {err(f)[1]:+.1f}%) | halves {err(f, t < mid)[0]:.2f} / {err(f, t >= mid)[0]:.2f}")
print("by the sale's price (miss by mesos today -> capped | sales changed, closer / farther):")
for lo, hi, lab in ((0, 1e4, "under 10k"), (1e4, 1e5, "10k-100k"), (1e5, 1e6, "100k-1M"), (1e6, 1e7, "1M-10M"), (1e7, 1e12, "10M+")):
    m = (10 ** y >= lo) & (10 ** y < hi)
    if m.sum(): print(f"  {lab:9s} {int(m.sum()):7,} sales {w[m].sum() / 1e9:6.2f}B | {err(today, m)[0]:6.2f}% -> {err(cap, m)[0]:6.2f}% | {int((ch & m).sum()):6,}: {int((c & m).sum()):,} / {int((fa & m).sum()):,}")
ci = fi = 0
for it in np.unique(item):
    m = item == it; a, b = err(today, m)[0], err(cap, m)[0]; ci += b < a - 1e-9; fi += b > a + 1e-9
print(f"items (by their own sales' mesos): closer {ci}, farther {fi} of {len(np.unique(item))}")
sk = np.flatnonzero(item == 1002000)[-1]; print(f"Brown Skullcap at its last sale: today {10 ** today[sk]:,.0f}, capped {10 ** cap[sk]:,.0f}")
# narrower: only where today's rule ignores an ask for being under S / 5 (the sales contradict the book), fair = that ask
far_lo = (n >= 1) & (An < S - np.log10(5)); cap5 = np.where(far_lo, An, today)
c5 = np.abs(cap5 - y) < np.abs(today - y) - 1e-9; f5 = np.abs(cap5 - y) > np.abs(today - y) + 1e-9
ci = fi = 0
for it in np.unique(item[far_lo]):
    m = item == it; a, b = err(today, m)[0], err(cap5, m)[0]; ci += b < a - 1e-9; fi += b > a + 1e-9
print(f"only when the ask is under S / 5: changes {far_lo.mean():.2%} of sales, closer {int(c5.sum()):,} / farther {int(f5.sum()):,}; "
      f"miss {err(today)[0]:.2f}% -> {err(cap5)[0]:.2f}%; items closer {ci} / farther {fi}; Skullcap {10 ** cap5[sk]:,.0f}")
