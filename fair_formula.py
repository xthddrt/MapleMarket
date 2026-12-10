"""The fair price of a group from its four numbers. Since 2026-12-10 ~17:00 (owner: "I want fair price to now be the lower
of median sales and median quotes for all items except NX"; "quote median should be divided by preimum and then used. so
min (s_med, q_med/prem)"; with only one of them, that one; OWNER_DECISIONS 164) every kind but NX (fair_min, fair_of):

    fair = min(S, Q / premium)

and NX keeps the blend (owner, 2026-12-07: "lets keep this one formula. lets implement this across all aspects of the
code. including fair, buy triggers, sell listing"; NX alone since 12-10: "NX has no credible low either ... its just fair
+ s-curve"):

    fair = S^w x (Q / premium)^(1 - w),    w = Ns / (Ns + Q_SAY x Nq)

  S, Q     the sales median and the quote median: the weighted median of the side's last points (price each, in logs),
           each counting half as much as the one H points newer; H an eighth of that side's N, 3 at least, 20 at most
           for sales and 50 for quotes; the last 6 x H points (20 at least) count
  Ns, Nq   the side's points, each 1 when new and halving every HALF_D days, as of now
  premium  how far quotes run over the next sale, by kind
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

The one place the rule lives: the server's refresh (research/lean/sales_fair.py: items) and every PC
(equip_feed.price: equipment copies) work their fairs out with it. Standard library only; times in ms.

    python fair_formula.py      its self-check
"""
import math

HALF_D = 4.0
HALF_MS = HALF_D * 86_400_000
N_PER = 8.0                                 # half every N / 8 points ...
SALES, QUOTES = (3.0, 20.0), (3.0, 50.0)    # ... inside these limits
Q_SAY = 0.1                                 # a quote's say in the weight, in sales (every kind, equipment too)
PREMIUM = {"stackable": 1.050, "scroll": 1.040, "NX": 1.100, "equipment": 1.100}   # (stackable: Etc, Use, stars too)
# (owner, 2026-12-09: "lets keep it just by kind. and best on all data is the new fit 1.05 1.04 1.1 1.1": the premium
#  that misses the next sale least at c = 0.1, every sale 11-10 to 12-09; was 1.043 / 1.041; research/premium)
# One-off (owner, 2026-12-07: "for the glove accuracy scroll, you will just not consider any quotes or sales above
# 1mil. one off exception"): Gloves Accuracy Scroll: Intermediate sells at 200-240k beside a cluster of 1.5-1.8M asks.
PRICE_MAX = {2040809: 1_000_000}            # item: the most a sale or a quote of it counts at, each


# THE CREDIBLE LOW (owner, 2026-12-10: "set that as our fair just going forward for all items so buy triggers also get
# filtered from it ... its just fair and the usual adjustments to fair"; then "fair = lower of today's and the credible
# low"): every item's fair but an NX piece's (owner, 2026-12-10 ~17:00: "NX has no credible low either and no, NX has no
# band"; OWNER_DECISIONS 164) is the lower of this formula's and the credible low, the cheapest offer another seller
# makes that is not a bargain and not alone:
#   the other sellers' offers read in the window (items CL_ITEM_MIN minutes, an equipment copy CL_EQUIP_H hours) and not
#   seen sold, each seller's cheapest, above our buy limit on this formula's fair (an offer we'd buy ourselves is a
#   bargain, not a price), the cheapest of them with another within CL_BAND over it. CL_BAND 15% since 2026-12-10 ~17:00
#   (owner: "2 offers in the last 60min for all other items and 24h for equips that are above the minimum buy target and
#   is within 15% of each other. instead of 10%"; the buy limit on the new fair, fair_min: "yes on whatever the buy limit
#   for new fair is"); 10% before.
# Backtest (all_7d.db, buys 12-05..12-09, each with the price-down counting only offers over our limit): today's fair
# +105.8M revenue less spent, 1,656 trades, 185.7M spent, 186 lots unsold; the lower of the two +108.0M, 1,343 trades,
# 139.5M spent, 0 losses, 166 lots unsold. The credible low as the fair outright lost (NX asks sit over their sales).
# Applied by the server's feed (central_server.feed_cl: items, every 5 minutes, low_offers.Store.credible) and the
# equipment table's "cl" (research/lean/sales_fair: equip_feed.price takes the lower).
CL_BAND, CL_ITEM_MIN, CL_EQUIP_H = 0.15, 60, 24


def credible_low(prices, above):
    """The credible low of these offers (each seller's cheapest, any order) over above (our buy limit): the cheapest one
    over above with another within CL_BAND over it; None without such a pair."""
    asks = sorted(p for p in prices if p is not None and p > (above or 0))
    for i, a in enumerate(asks[:-1]):
        if asks[i + 1] - a <= CL_BAND * a + 1e-9:   # (exactly CL_BAND over counts: 100 x 1.15 is 114.999... in floats)
            return a
    return None


def kind(item_id, category, is_cash):
    """The premium's kind (an item the game's table doesn't have: NX, as the Fair tab's)."""
    if is_cash is None or is_cash:
        return "NX"
    if category == "Equip":
        return "equipment"
    return "scroll" if int(item_id) // 10000 == 204 else "stackable"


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
    """The blended fair (log10, NX's since 2026-12-10: fair_of) from the sales median s and the quote median q (log10;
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


BLEND_KINDS = ("NX",)   # the kinds still on the blend (fair); every other kind's fair is fair_min


def fair_of(kind_, s, ns, q, nq):
    """The fair (log10) of a group of this kind (kind: NX, scroll, stackable, equipment): NX the blend (fair), every other
    kind the lower of its sales median and its quote median over its premium (fair_min)."""
    if kind_ in BLEND_KINDS:
        return fair(s, ns, q, nq, PREMIUM[kind_])
    return fair_min(s, q, PREMIUM[kind_])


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
    assert kind(2040000, "Use", 0) == "scroll" and kind(4000000, "Etc", 0) == "stackable" and kind(1002000, "Equip", 0) == "equipment"
    assert kind(5000000, "Cash", 1) == "NX" and kind(1, None, None) == "NX" and kind(1002000, "Equip", 1) == "NX"
    # the lower of the two (every kind but NX): Dark Cleave's variant 12-10 (S 3,299,999, Q 2,599,999: Q / 1.1 the lower);
    # one side only: that one; NX still the blend
    lg = math.log10
    assert abs(fair_min(lg(3_299_999), lg(2_599_999), 1.1) - lg(2_599_999 / 1.1)) < 1e-12
    assert fair_min(lg(100), lg(1_000), 1.04) == lg(100) and fair_min(5.0, None, 1.1) == 5.0 and fair_min(None, None, 1.1) is None
    assert abs(fair_min(None, 5.0, 1.05) - (5.0 - lg(1.05))) < 1e-12
    assert fair_of("NX", 5.0, 5, 6.0 + lg(1.1), 50) == fair(5.0, 5, 6.0 + lg(1.1), 50, 1.1)
    assert fair_of("scroll", 5.0, 5, 6.0, 50) == 5.0 and abs(fair_of("equipment", 6.0, 5, 6.0, 50) - (6.0 - lg(1.1))) < 1e-12
    # the credible low, within 15%: Dark Cleave 12-10 (1,799,999 with 2,005,000 11.4% over it); Blue Sauna Robe (the
    # bargains under our limit 54,191 left out); the 3-slot Work Gloves (60,000 and 69,400 15.7% apart: none)
    assert credible_low([2_200_000, 1_799_999, 2_005_000, 2_149_999], 1_592_127) == 1_799_999
    assert credible_low([5_000, 8_500, 9_000, 70_000, 75_000], 54_191) == 70_000
    assert credible_low([60_000, 69_400], 21_649) is None and credible_low([], 0) is None and credible_low([5], None) is None
    assert credible_low([100, 115], 0) == 100 and credible_low([100, 116], 0) is None
    print("fair_formula self-check ok")


if __name__ == "__main__":
    self_check()
