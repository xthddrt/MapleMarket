"""The fair price of a group from its four numbers: the two formulas and the medians under them. Which formula and
which premium a kind takes is pricing.py's table (pricing.fair): every kind but NX the lower of the two (owner,
2026-12-10: "I want fair price to now be the lower of median sales and median quotes for all items except NX"; "quote
median should be divided by preimum and then used. so min (s_med, q_med/prem)"; OWNER_DECISIONS 164)

    fair_min = min(S, Q / premium)

and NX the blend (owner, 2026-12-07: "lets keep this one formula"; NX alone since 12-10)

    fair = S^w x (Q / premium)^(1 - w),    w = Ns / (Ns + Q_SAY x Nq)

  S, Q     the sales median and the quote median: the weighted median of the side's last points (price each, in logs),
           each counting half as much as the one H points newer; H an eighth of that side's N, 3 at least, 20 at most
           for sales and 50 for quotes; the last 6 x H points (20 at least) count
  Ns, Nq   the side's points, each 1 when new and halving every HALF_D days, as of now
  premium  how far quotes run over the next sale, by kind (pricing.KINDS)
  Q_SAY    what a quote counts for, in sales: 0.1, ten quotes a sale, however many (owner, 2026-12-09: "implement this
           c = 0.1 weight for quotes across all items and update the server and all production code with it"; until
           then 10 / (Nq + 30) each, never more than 10 sales' worth in all). Backtest of 12-09 (every sale 11-09 to
           12-09, the miss on the next sale, mesos-weighted, ordinary sales): best c by kind about 0.1 for NX, 0.16 for
           stars, 0.04 for Etc, no gain for scrolls, 0.5 for equipment (13.21% at 0.1 against 12.91% on the old weight);
           the owner chose 0.1 for every kind.
No sales: Q / premium. No quotes: S.

A group: a non-equipment item; an equipment copy its item, stats and slots left. A quote: an unsold listing of the first
read of a shop (one opening: the game's seller and shop ids), our own stores' left out. Measured in research/four_metrics (RESULTS.md: every sale 11-09 to
12-06, 4 expanding folds; the mean miss of the next sale 10.82% on S alone, 10.31% on this; equipment 21.7 -> 19.1%).

The server's refresh (research/lean/sales_fair.py: items) and every PC (equip_feed.price: equipment copies) work their
fairs out with it. Standard library only; times in ms.

    python fair_formula.py      its self-check
"""
import math

HALF_D = 4.0
HALF_MS = HALF_D * 86_400_000
N_PER = 8.0                                 # half every N / 8 points ...
SALES, QUOTES = (3.0, 20.0), (3.0, 50.0)    # ... inside these limits
Q_SAY = 0.1                                 # a quote's say in the weight, in sales (every kind, equipment too)
# One-off (owner, 2026-12-07: "for the glove accuracy scroll, you will just not consider any quotes or sales above
# 1mil. one off exception"): Gloves Accuracy Scroll: Intermediate sells at 200-240k beside a cluster of 1.5-1.8M asks.
PRICE_MAX = {2040809: 1_000_000}            # item: the most a sale or a quote of it counts at, each


# THE CREDIBLE LOW (owner, 2026-12-10: "fair = lower of today's and the credible low"; pricing.list_fair): the cheapest
# offer another seller makes that is not a bargain and not alone: the other sellers' offers read in the kind's window
# and not seen sold, each seller's cheapest, over our bargain line on the formula's fair (pricing.bargain: an offer we
# would buy ourselves is no price), the cheapest of them with another within the band over it (pricing.CL_BAND, 15%
# since 2026-12-10 ~17:00; 10% before).
# Backtest (all_7d.db, buys 12-05..12-09): today's fair +105.8M revenue less spent, 1,656 trades, 186 lots unsold; the
# lower of the two +108.0M, 1,343 trades, 0 losses, 166 lots unsold. The credible low as the fair outright lost.
def credible_low(prices, above, band):
    """The credible low of these offers (each seller's cheapest, any order) over above: the cheapest one over above with
    another within band over it; None without such a pair."""
    asks = sorted(p for p in prices if p is not None and p > (above or 0))
    for i, a in enumerate(asks[:-1]):
        if asks[i + 1] - a <= band * a + 1e-9:   # (exactly the band over counts: 100 x 1.15 is 114.999... in floats)
            return a
    return None


def keep(limits):
    """The points a side keeps: all a later, higher N can ask for."""
    return int(6 * limits[1])


def half_n(n, limits):
    """How many points newer a point counts double: an eighth of the side's N, inside the side's limits."""
    return min(limits[1], max(limits[0], n / N_PER))


def wmedian(lps, half):
    """The weighted median of the newest 6 x half (20 at least) of the log prices, oldest first, each counting half as
    much as the one `half` newer: the value where the weights, the values sorted, first reach half."""
    lps = lps[-max(int(6 * half), 20):]
    n = len(lps)
    pairs = sorted((x, 0.5 ** ((n - 1 - i) / half)) for i, x in enumerate(lps))
    mid, c = sum(w for _, w in pairs) / 2, 0.0
    for x, w in pairs:
        c += w
        if c >= mid:
            return x
    return pairs[-1][0]


def n_at(n, n_t, now):
    """N as of `now` from its value at its newest point's time n_t (None: no point yet)."""
    return 0.0 if n_t is None or not n else n * 0.5 ** (max(0.0, now - n_t) / HALF_MS)


def add_n(n, n_t, t):
    """(N, its time) after a point at t; one uploaded late counts as of the newest."""
    if n_t is None or t >= n_t:
        return n_at(n, n_t, t) + 1.0, t
    return n + 0.5 ** ((n_t - t) / HALF_MS), n_t


def weight(ns, nq):
    """The sales median's share of the fair."""
    d = ns + Q_SAY * nq
    return ns / d if d > 0 else 1.0


def fair(s, ns, q, nq, premium):
    """The blended fair (log10, NX's since 2026-12-10: pricing.fair) from the sales median s and the quote median q (log10;
    None: none) and their N's as of now."""
    if q is None:
        return s
    q -= math.log10(premium)
    if s is None:
        return q
    w = weight(ns, nq)
    return w * s + (1 - w) * q


def fair_min(s, q, premium):
    """The fair (log10) of every kind but NX (owner, 2026-12-10, OWNER_DECISIONS 164): the lower of the sales median s and
    the quote median q over the kind's premium (log10; None: none); only one of them: that one; neither: None."""
    if q is not None:
        q -= math.log10(premium)
    sides = [x for x in (s, q) if x is not None]
    return min(sides) if sides else None


def self_check():
    assert half_n(1.0, SALES) == 3.0 and half_n(80.0, SALES) == 10.0 and half_n(1e4, SALES) == 20.0 and half_n(1e4, QUOTES) == 50.0
    assert keep(SALES) == 120 and keep(QUOTES) == 300
    assert wmedian([1.0, 5.0], 3.0) == 5.0 and wmedian([3.0, 1.0, 2.0], 3.0) == 2.0
    assert wmedian([9.0] * 5 + [1.0] * 20, 3.0) == 1.0   # (only the newest 20 count at half 3)
    day = 86_400_000
    n, t = add_n(0.0, None, 0)
    n, t = add_n(n, t, 4 * day)            # (the first one four days old: half)
    assert (n, t) == (1.5, 4 * day) and n_at(n, t, 8 * day) == 0.75 and n_at(n, t, 0) == 1.5
    assert add_n(n, t, 0) == (2.0, 4 * day)   # (a point uploaded late: its weight as of the newest)
    assert fair(None, 0, None, 0, 1.1) is None and fair(5.0, 3, None, 0, 1.1) == 5.0
    assert abs(fair(None, 0, 5.0, 9, 1.1) - (5.0 - math.log10(1.1))) < 1e-12
    assert weight(10, 0) == 1.0 and weight(0, 0) == 1.0 and abs(weight(5, 50) - 0.5) < 1e-12   # (50 quotes: 5 sales' worth)
    assert abs(weight(16, 872) - 16 / 103.2) < 1e-12 and weight(1, 1e9) < 1e-7              # (no ceiling on the quotes' say)
    f = fair(5.0, 5, 6.0 + math.log10(1.1), 50, 1.1)
    assert abs(f - 5.5) < 1e-12
    # the lower of the two (every kind but NX): Dark Cleave's variant 12-10 (S 3,299,999, Q 2,599,999: Q / 1.1 the lower);
    # one side only: that one; NX still the blend
    lg = math.log10
    assert abs(fair_min(lg(3_299_999), lg(2_599_999), 1.1) - lg(2_599_999 / 1.1)) < 1e-12
    assert fair_min(lg(100), lg(1_000), 1.04) == lg(100) and fair_min(5.0, None, 1.1) == 5.0 and fair_min(None, None, 1.1) is None
    assert abs(fair_min(None, 5.0, 1.05) - (5.0 - lg(1.05))) < 1e-12
    # the credible low, within 15%: Dark Cleave 12-10 (1,799,999 with 2,005,000 11.4% over it); Blue Sauna Robe (the
    # bargains under our limit 54,191 left out); the 3-slot Work Gloves (60,000 and 69,400 15.7% apart: none)
    assert credible_low([2_200_000, 1_799_999, 2_005_000, 2_149_999], 1_592_127, 0.15) == 1_799_999
    assert credible_low([5_000, 8_500, 9_000, 70_000, 75_000], 54_191, 0.15) == 70_000
    assert credible_low([60_000, 69_400], 21_649, 0.15) is None and credible_low([], 0, 0.15) is None and credible_low([5], None, 0.15) is None
    assert credible_low([100, 115], 0, 0.15) == 100 and credible_low([100, 116], 0, 0.15) is None and credible_low([100, 109], 0, 0.10) == 100
    print("fair_formula self-check ok")


if __name__ == "__main__":
    self_check()
