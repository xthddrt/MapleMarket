"""The fair price of a group from its four numbers: the two formulas and the medians under them.

    the blend   fair = S^w x (Q / premium)^(1 - w),    w = Ns / (Ns + Q_SAY x Nq)

THE fair, every kind, NX too: the most accurate (owner, 2026-12-14; OWNER_DECISIONS 215). Smoothed (below) it is what the
Fair and Variants tabs show and our stores list at (pricing.store_fair); step 2 of pricing.py can take it when the other
sellers' offers are all over the lower. No sales: Q / premium. No quotes: S.

    the lower   fair_min = min(S, Q / premium)

what we buy on, every kind (OWNER_DECISIONS 164, 250): pricing.py's step 1 (pricing.fair; its KINDS table says which of the
two a kind takes).

  S, Q     the sales median and the quote median: the weighted median of the side's kept points (price each, in logs),
           each counting half as much as the one H points newer; H an eighth of that side's N, 2 to 10 for sales and
           3 to 25 for quotes; every kept point counts (no window: cutting at the newest max(6 H, 20) or at N missed
           the same). One group's sales H is a fixed 20, a one-off: SALES_HALF_FIXED
  Ns, Nq   the side's points, each 1 when new and halving every HALF_D days, as of now
  the cut  S and Q are taken without the outliers (OWNER_DECISIONS 330, 331): the sales under S / CUT and the offers over
           Q x CUT are left out, the median taken again without them (cut_median), the side's N less their share; looked
           at anew every refresh, no point is out for good. One pair of medians for everything: the fair, what we buy on
           (the lower), the chance it sells, the bids
  premium  how far quotes run over the next sale, by kind (PREMIUM: the owner's, 2026-12-15; OWNER_DECISIONS 216).
           No quote is left out for its price against the sales (265)
  Q_SAY    what a quote counts for, in sales: 0.05, twenty quotes a sale (C = 20 in the research)
The 4 held items have a premium and a count of quotes a sale of their own, fitted on their own sales (OWN).
H, HALF_D, Q_SAY and the premiums are fitted on the miss of the next sale, weighted by mesos, every sale of a traded item
(research/bt/half_life_grid.py on the market tape, tools/market_tape.py; with the cut by research/bt/rolling_cv.py).

    smoothed    shown = was + PULL x (blend - was),  never under the lower

Every 15-minute refresh moves the fair it showed (was) a quarter of the way to the blend of now (owner, 2026-12-25;
OWNER_DECISIONS 332), whether it read anything of the group or not (smooth(); 336: while only one that read a sale or a quote
did, a copy seldom seen stood where it was, 50.9M for a 17,000 mail). Neither it nor the blend is ever under the
lower, so no bid goes by it (pricing.bid_on) but the held items' (pricing.held_bid).

A group: a non-equipment item; an equipment copy its item, stats and slots left. A quote: an unsold listing of the first
read of a shop (one opening: the game's seller and shop ids), our own stores' as anyone's (OWNER_DECISIONS 251).

The one place the rule lives: the server's refresh (research/lean/sales_fair.py: items) and every PC
(equip_feed.price: equipment copies) work their fairs out with it. Standard library only; times in ms.

    python fair_formula.py      its self-check
"""
import math

HALF_D = 1.0
HALF_MS = HALF_D * 86_400_000
N_PER = 8.0                                 # half every N / 8 points ...
SALES, QUOTES = (2.0, 10.0), (3.0, 25.0)    # ... inside these limits
KEEPS = {SALES: 60, QUOTES: 300}            # the points a side keeps: 6 x its longest H at least
Q_SAY = 0.05                                # a quote's say in the weight, in sales (every kind)
PREMIUM = {"stackable": 1.060, "scroll": 1.040, "NX": 1.100, "equipment": 1.090}   # (stackable: Etc, Use, stars too)
# One-off (owner, 2026-12-07): Gloves Accuracy Scroll: Intermediate sells at 200-240k beside a cluster of 1.5-1.8M asks.
# One-off (owner, 2026-12-29; OWNER_DECISIONS 353): Work Gloves MATK 8 (WDEF 6, CR 2, 0 slots) sells at about 640k; most of its offers
# stand at 11-14M, to pass for the WATK 8 glove's (about 15M).
MATK_GLOVE = '1082000|[[["CR", 2], ["MATK", 8], ["WDEF", 6]], 0]'
PRICE_MAX = {2040809: 1_000_000, MATK_GLOVE: 2_500_000}   # item, or an equipment group's key: a sale or a quote of it over this (price each) is left out
# One-off (owner, 2026-12-15; OWNER_DECISIONS 244): Work Gloves WDEF 6, CR 2, 5 slots left. A third of its sales are throwaways
# (1,500-300,000 beside 0.9-1.3M), and a median halving every 2 sales follows them down: 259,999 for a 1.1M glove, 950,000 at 20.
# 12 to 20 score alike, under 10 it still collapses, 30 starts to lag (research/adaptive_depth/replay6.py; replay7.py the rule as
# built). The owner looked through every equipment: this one alone.
SALES_HALF_FIXED = {'1082000|[[["CR", 2], ["WDEF", 6]], 5]': 20.0}   # equipment group (item|copy key): its sales H
# The held items' own blend (owner, 2026-12-29; OWNER_DECISIONS 352): {group key: (quotes that count for one sale, premium)}. On the
# numbers of everything NX and equipment their fairs stood 3% (ring), 1.6% (scepter) and 7% (gloves) under what they sold at. Fitted
# by research/bt/item_fit.py; their medians, half-lives and cut stay the formula's.
OWN = {"1112223": (10, 1.06),      # the Ink-and-Wash Painting Name Tag Ring
       "1702048": (2, 1.075),      # the Soft Chocolate Fondue Scepter
       "2040801": (160, 1.04),     # Gloves Attack Scroll: Intermediate, GFA 60%
       '1082000|[[["CR", 2], ["WATK", 10], ["WDEF", 6]], 0]': (7, 1.025)}   # the Work Gloves copy
PULL = 0.25                                 # the share of the way to its blend a refresh moves the fair (owner, 2026-12-25; 332)
SETTLED = 0.001                             # a fair this near its blend (log10: 0.23%) is there: it stands until the blend moves


# THE CREDIBLE LOW (owner, 2026-12-10; OWNER_DECISIONS 164): the cheapest offer another seller makes that is not a bargain and not
# alone. The caller gives the offers read in the kind's window and not seen sold, each seller's cheapest, and our bargain line on
# the formula's fair (pricing.bargain: an offer we would buy ourselves is no price). What it does to a price: pricing.list_fair.
def credible_low(prices, above, band):
    """The credible low of these offers (each seller's cheapest, any order) over above: the cheapest one over above with
    another within band over it (pricing.CL_BAND); None without such a pair."""
    asks = sorted(p for p in prices if p is not None and p > (above or 0))
    for i, a in enumerate(asks[:-1]):
        if asks[i + 1] - a <= band * a + 1e-9:   # (exactly the band over counts: 100 x 1.15 is 114.999... in floats)
            return a
    return None


def kind(item_id, category, is_cash):
    """The premium's kind (an item the game's table doesn't have: NX, as the Fair tab's)."""
    if is_cash is None or is_cash:
        return "NX"
    if category == "Equip":
        return "equipment"
    return "scroll" if int(item_id) // 10000 == 204 else "stackable"


def _weighted(lps, half):
    """[(price, weight)] by price, of the log prices oldest first: each weighs half as much as the one `half` newer."""
    n = len(lps)
    return sorted((x, 0.5 ** ((n - 1 - i) / half)) for i, x in enumerate(lps))


def _middle(pairs, tot):
    """The price where the weights of these pairs (by price) first reach half of tot, their sum."""
    mid, c = tot / 2, 0.0
    for x, w in pairs:
        c += w
        if c >= mid:
            return x
    return pairs[-1][0]


# THE CUT (owner, 2026-12-25; OWNER_DECISIONS 330, 331): out are the sales under their median / CUT and the offers over theirs x CUT.
# High sales and low offers stay in: leaving them out never missed less.
CUT = 1.5


def cut_median(lps, half, high):
    """(the weighted median (wmedian) of the points left after the cut, the share of the weights they are, how many are out): the
    log prices oldest first; out are those over the median x CUT (high: offers) or under the median / CUT (sales)."""
    pairs = _weighted(lps, half)
    tot = sum(w for _, w in pairs)
    m, by = _middle(pairs, tot), math.log10(CUT) + 1e-9
    left = [p for p in pairs if (p[0] <= m + by if high else p[0] >= m - by)]
    if len(left) == len(pairs):
        return m, 1.0, 0
    kept = sum(w for _, w in left)
    return _middle(left, kept), kept / tot, len(pairs) - len(left)


def cut_sales(lps, half):
    """cut_median of a group's sales (log prices, oldest first) at its H (half_n of its N, or its one-off)."""
    return cut_median(lps, half, False)


def cut_quotes(lps, nq):
    """cut_median of a group's offers (log prices, oldest first), nq their N as of the newest."""
    return cut_median(lps, half_n(nq, QUOTES), True)


def keep(limits):
    """The points a side keeps (KEEPS; those further back would weigh under 2% together, but for the one-off H of 20)."""
    return KEEPS[limits]


def half_n(n, limits):
    """How many points newer a point counts double: an eighth of the side's N, inside the side's limits."""
    return min(limits[1], max(limits[0], n / N_PER))


def own(key, premium=None):
    """(premium, what a quote counts for in sales) of a group: its own (OWN), else (premium, Q_SAY), its kind's; None without either."""
    if key in OWN:
        return OWN[key][1], 1 / OWN[key][0]
    return None if premium is None else (premium, Q_SAY)


def one_off(key):
    """What is a group's alone, for whoever puts its table group together (none: {}): "sh" its SALES_HALF_FIXED, "own" its own().
    equip_feed.price takes them in place of half_n's H and the kind's premium and Q_SAY."""
    return {**({"sh": SALES_HALF_FIXED[key]} if key in SALES_HALF_FIXED else {}), **({"own": own(key)} if key in OWN else {})}


def wmedian(lps, half):
    """The weighted median of the log prices (all of them, oldest first), each counting half as much as the one `half`
    newer: the value where the weights, the values sorted, first reach half."""
    pairs = _weighted(lps, half)
    return _middle(pairs, sum(w for _, w in pairs))


def n_at(n, n_t, now):
    """N as of `now` from its value at its newest point's time n_t (None: no point yet)."""
    return 0.0 if n_t is None or not n else n * 0.5 ** (max(0.0, now - n_t) / HALF_MS)


def add_n(n, n_t, t):
    """(N, its time) after a point at t; one uploaded late counts as of the newest."""
    if n_t is None or t >= n_t:
        return n_at(n, n_t, t) + 1.0, t
    return n + 0.5 ** ((n_t - t) / HALF_MS), n_t


def weight(ns, nq, say=Q_SAY):
    """The sales median's share of the fair. say: what a quote counts for, in sales."""
    d = ns + say * nq
    return ns / d if d > 0 else 1.0


def fair(s, ns, q, nq, premium, say=Q_SAY):
    """The blend (log10) of the sales median s and the quote median q (log10; None: none) by their N's as of now."""
    if q is None:
        return s
    q -= math.log10(premium)
    if s is None:
        return q
    w = weight(ns, nq, say)
    return w * s + (1 - w) * q


def fair_min(s, q, premium):
    """The lower (log10) of the sales median s and the quote median q over the premium (log10; None: none); only one of them:
    that one; neither: None (pricing.fair's "lower")."""
    if q is not None:
        q -= math.log10(premium)
    sides = [x for x in (s, q) if x is not None]
    return min(sides) if sides else None


def smooth(was, raw, floor=None):
    """The fair (log10) a refresh shows: the one the refresh before showed (was; None: none yet, raw itself) moved PULL of the way to
    raw, the blend now, or as it was when it is there (SETTLED); never under floor (fair_min's, None: none). raw None: was."""
    if raw is None:
        return was
    f = raw if was is None else was if abs(raw - was) < SETTLED else was + PULL * (raw - was)
    return floor if floor is not None and f < floor else f


def line(sales, quotes, premium, half=None, last=None, step=900_000, until=None, say=Q_SAY):
    """The fair (log10) as every refresh since the first point would have shown it by the rule of now: (the refresh's time, fair) for
    each quarter hour (step, ms) that brought something, and for the ones after it until the fair is at its blend (after the last that
    did: only up to `until`, ms; None: none). sales, quotes: [(t ms, log price)], each in time order; half: the group's one-off H
    (SALES_HALF_FIXED). last: only its last so many quarter hours with something new, begun at the blend of then (a start 100 back is
    forgotten by the end)."""
    st, sl, qt, ql = [t for t, _ in sales], [p for _, p in sales], [t for t, _ in quotes], [p for _, p in quotes]
    bins = sorted({t // step for t in st} | {t // step for t in qt})
    i = j = 0
    ns, nst, nq, nqt, f, S, Q, T = 0.0, None, 0.0, None, None, None, None, None
    for b in bins[-last:] if last else bins:
        while f is not None and T < b * step and (g := smooth(f, raw, low)) != f:   # (nothing new, on its way still)
            T, f = T + step, g
            yield T, f
        T, si, qj = (b + 1) * step, i, j
        while i < len(st) and st[i] < T:
            ns, nst = add_n(ns, nst, st[i])
            i += 1
        while j < len(qt) and qt[j] < T:
            nq, nqt = add_n(nq, nqt, qt[j])
            j += 1
        if i > si:
            S = cut_sales(sl[max(0, i - KEEPS[SALES]):i], half or half_n(ns, SALES))
        if j > qj:
            Q = cut_quotes(ql[max(0, j - KEEPS[QUOTES]):j], nq)
        s, q = S and S[0], Q and Q[0]
        raw = fair(s, n_at(ns, nst, T) * S[1] if S else 0.0, q, n_at(nq, nqt, T) * Q[1] if Q else 0.0, premium, say)
        low = fair_min(s, q, premium)
        f = smooth(f, raw, low)
        yield T, f
    while until is not None and f is not None and T + step <= until and (g := smooth(f, raw, low)) != f:
        T, f = T + step, g
        yield T, f


def line_of(key, sales, quotes, premium, **kw):
    """line() of a group by its key: with its own numbers where it has some (own, SALES_HALF_FIXED, a copy's PRICE_MAX), else its kind's premium."""
    if key in PRICE_MAX:
        sales, quotes = ([x for x in side if x[1] <= math.log10(PRICE_MAX[key])] for side in (sales, quotes))
    premium, say = own(key, premium)
    return line(sales, quotes, premium, SALES_HALF_FIXED.get(key), say=say, **kw)


def self_check():
    assert half_n(1.0, SALES) == 2.0 and half_n(40.0, SALES) == 5.0 and half_n(1e4, SALES) == 10.0 and half_n(1e4, QUOTES) == 25.0
    assert keep(SALES) == 60 and keep(QUOTES) == 300
    glove = next(iter(SALES_HALF_FIXED))
    assert one_off(glove) == {"sh": 20.0} and one_off("1082000") == {} and one_off(glove.replace("5]", "4]")) == {}
    # the held items' own numbers: the scepter's, 2 quotes a sale; any other item its kind's
    assert own("1702048", 1.1) == (1.075, 0.5) and own("1702049", 1.1) == (1.1, Q_SAY) and own("1702049") is None and "own" in one_off(list(OWN)[3])
    assert abs(fair(6.0, 1, 7.0, 2, *own("1702048")) - (6.5 - math.log10(1.075) / 2)) < 1e-12
    pq = [(i * 900_000 + 5, 2.1) for i in range(3)]
    assert [f for _, f in line_of("1702048", [(5, 2.0)], pq, 1.1)] == [f for _, f in line([(5, 2.0)], pq, 1.075, say=0.5)] != [f for _, f in line([(5, 2.0)], pq, 1.1)]
    assert [f for _, f in line_of(MATK_GLOVE, [(5, 5.8), (6, 7.0)], [(7, 7.1), (8, 5.9)], 1.09)] == [f for _, f in line([(5, 5.8)], [(8, 5.9)], 1.09)]
    # (the glove's week: 1 throwaway in 3 the newest two. Halving every 2 the median is a throwaway, every 20 a real sale)
    week = [6.0, 6.0, 3.3] * 6 + [3.3, 3.3]
    assert wmedian(week, half_n(8.0, SALES)) == 3.3 and wmedian(week, SALES_HALF_FIXED[glove]) == 6.0
    assert wmedian([1.0, 5.0], 3.0) == 5.0 and wmedian([3.0, 1.0, 2.0], 3.0) == 2.0
    assert wmedian([9.0] * 5 + [1.0] * 20, 3.0) == 1.0   # (the 9s 20+ points back weigh 1% of the rest: the newest decide)
    assert wmedian([9.0] * 3 + [1.0] * 2, 1.0) == 1.0 and wmedian([9.0] * 3 + [1.0] * 2, 9.0) == 9.0
    a, b = math.log10(100), math.log10(120)
    assert cut_sales([a, a, a, math.log10(60)], 10.0)[::2] == (a, 1) and cut_sales([a, a, a, math.log10(70)], 10.0) == (a, 1.0, 0)
    assert cut_sales([a, a, math.log10(900)], 10.0) == (a, 1.0, 0) and cut_quotes([a, a, math.log10(10)], 1.0) == (a, 1.0, 0)
    m, k, out = cut_quotes([a, a, b, b, math.log10(500)], 3.0)   # (the median of all five b, the four left a on the older side)
    assert out == 1 and abs(k - (1 - 1 / sum(0.5 ** (i / 3) for i in range(5)))) < 1e-12 and m == b
    assert cut_sales([a, a, a, 1.0, 1.0], 2.0)[0] == 1.0   # (most of the weight at the low price: that is the price, nothing cut)
    step, pts = 900_000, [(i * 900_000 + 5, 2.0) for i in range(300)]
    whole = list(line(pts, [(t, 2.1) for t, _ in pts], 1.1))
    assert len(whole) == 300 and whole[0][0] == step and abs(whole[-1][1] - list(line(pts, [(t, 2.1) for t, _ in pts], 1.1, last=100))[-1][1]) < 1e-9
    assert abs(list(line([(5, 2.1), (step + 5, 2.0), (step + 6, 2.0)], [], 1.1))[-1][1] - (2.1 - PULL * 0.1)) < 1e-12   # (two new sales after one)
    assert abs(list(line([(5, 2.1), (3 * step + 5, 2.0)], [], 1.1))[-1][1] - (2.1 - PULL * 0.1)) < 1e-12   # (nothing read in between)
    idle = list(line([(5, 2.1), (step + 5, 2.0), (step + 6, 2.0), (200 * step + 5, 2.0)], [], 1.1))   # (...a fair on its way goes on, 15 minutes at a time, to its blend)
    assert [t // step for t, _ in idle] == [*range(1, len(idle)), 201] and abs(idle[2][1] - (2.1 - 0.1 * (1 - (1 - PULL) ** 2))) < 1e-12
    assert abs(idle[-1][1] - 2.0) < SETTLED and smooth(2.0005, 2.0) == 2.0005 and smooth(2.0005, 2.0, 2.0008) == 2.0008
    day = 86_400_000
    n, t = add_n(0.0, None, 0)
    n, t = add_n(n, t, day)                # (the first one a day old: half)
    assert (n, t) == (1.5, day) and n_at(n, t, 2 * day) == 0.75 and n_at(n, t, 0) == 1.5
    assert add_n(n, t, 0) == (2.0, day)    # (a point uploaded late: its weight as of the newest)
    assert fair(None, 0, None, 0, 1.1) is None and fair(5.0, 3, None, 0, 1.1) == 5.0
    assert abs(fair(None, 0, 5.0, 9, 1.1) - (5.0 - math.log10(1.1))) < 1e-12
    assert weight(10, 0) == 1.0 and weight(0, 0) == 1.0 and abs(weight(5, 100) - 0.5) < 1e-12   # (100 quotes: 5 sales' worth)
    assert abs(weight(16, 872) - 16 / 59.6) < 1e-12 and weight(1, 1e9) < 1e-7                # (no ceiling on the quotes' say)
    f = fair(5.0, 5, 6.0 + math.log10(1.1), 100, 1.1)
    assert abs(f - 5.5) < 1e-12
    assert kind(2040000, "Use", 0) == "scroll" and kind(4000000, "Etc", 0) == "stackable" and kind(1002000, "Equip", 0) == "equipment"
    assert kind(5000000, "Cash", 1) == "NX" and kind(1, None, None) == "NX" and kind(1002000, "Equip", 1) == "NX"
    # every kind the blend on its premium: Dark Cleave's variant 12-10 (S 3,299,999, Q 2,599,999) at even weights
    lg = math.log10
    assert abs(fair(lg(3_299_999), 5, lg(2_599_999), 100, PREMIUM["equipment"]) - (lg(3_299_999) + lg(2_599_999 / PREMIUM["equipment"])) / 2) < 1e-12
    # the lower: Dark Cleave's variant 12-10 (Q / premium the lower); one side only: that one
    assert abs(fair_min(lg(3_299_999), lg(2_599_999), 1.1) - lg(2_599_999 / 1.1)) < 1e-12
    assert fair_min(lg(100), lg(1_000), 1.04) == lg(100) and fair_min(5.0, None, 1.1) == 5.0 and fair_min(None, None, 1.1) is None
    assert abs(fair_min(None, 5.0, 1.05) - (5.0 - lg(1.05))) < 1e-12
    # the smoothing: a quarter of the way; never under the lower; none before: the blend itself; no blend: where it was
    assert abs(smooth(5.0, 5.2) - 5.05) < 1e-12 and smooth(None, 5.2) == 5.2
    assert smooth(5.0, 5.4, floor=5.3) == 5.3 and smooth(5.0, None) == 5.0
    # the credible low, within 15%: Dark Cleave 12-10 (1,799,999 with 2,005,000 11.4% over it); Blue Sauna Robe (the
    # bargains under our limit 54,191 left out); the 3-slot Work Gloves (60,000 and 69,400 15.7% apart: none)
    assert credible_low([2_200_000, 1_799_999, 2_005_000, 2_149_999], 1_592_127, 0.15) == 1_799_999
    assert credible_low([5_000, 8_500, 9_000, 70_000, 75_000], 54_191, 0.15) == 70_000
    assert credible_low([60_000, 69_400], 21_649, 0.15) is None and credible_low([], 0, 0.15) is None and credible_low([5], None, 0.15) is None
    assert credible_low([100, 115], 0, 0.15) == 100 and credible_low([100, 116], 0, 0.15) is None and credible_low([100, 109], 0, 0.10) == 100
    print("fair_formula self-check ok")


if __name__ == "__main__":
    self_check()
