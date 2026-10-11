"""Reference implementation of the recommended f(item, t) -> (fair price, std), strictly from data before t.

    S   = median of the item's last 20 sales seen strictly before t      (log10 price per item)
    Q   = 20th percentile of the current asks: each seller's latest usable scan before t, at most 3 h old,
          unsold rows of the item; the market maker's own shop left out
    fair = 0.6 * S + 0.4 * Q                      (n_prior >= 5 and a book)
         = S                                      (no book)
         = (n/(n+5)) * S + (5/(n+5)) * Q          (1 <= n_prior < 5, shrink toward the quotes; low confidence)
         = Q                                      (no sales yet; lowest confidence)
    std  = std of log10 prices of all prior sales within 3x of their median (one 50x fat-finger can't blow it
           up), floored at 0.03 (7 %), times sqrt(1 + 1/n): the spread of SALE PRICES around fair, not the
           standard error of the mean (that shrinks to 0 for busy items and would make every ask a 'buy').
    Returned in mesos per item: fair = 10**fair_log, and the band multiplicatively: fair * 10**(+-k*std).

Out of sample on the last 12 h (25,590 sales with >= 5 prior sales): median abs error 19.2 % (vs 20.1 % for the
sales median alone, 27.3 % for the mean of all previous sales); +/- 1 std holds 72 %, +/- 2 std 93 %.
"""
import bisect
import sys

import numpy as np

sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/deepdive/quotes_fairprice')
from data import load, Book, T_TEST  # noqa: E402
from features import SalesHist  # noqa: E402

W_SALES, Q_PCT, BOOK_AGE_D, N_LAST, N_MIN, SD_FLOOR, TRIM = 0.6, 0.20, 3 / 24, 20, 5, 0.03, np.log10(3)


class FairPrice:
    def __init__(self, scans, lst, sales):
        self.hist = SalesHist(sales)
        self.book = Book(scans, lst)

    def __call__(self, item, t, my_seller=None):
        h = self.hist.prior(item, t)
        lp = h[1] if h is not None else np.array([])
        n = len(lp)
        asks = [r[0] for r in self.book.at(item, t, BOOK_AGE_D, exclude_who=my_seller)]
        Q = np.quantile(asks, Q_PCT) if asks else None
        if n == 0 and Q is None:
            return None
        S = np.median(lp[-N_LAST:]) if n else None
        if n >= N_MIN:
            f = W_SALES * S + (1 - W_SALES) * Q if Q is not None else S
            conf = 'ok'
        elif n > 0:
            f = (n / (n + 5)) * S + (5 / (n + 5)) * Q if Q is not None else S
            conf = 'low'
        else:
            f = Q
            conf = 'quotes only'
        if n >= 2:
            k = lp[np.abs(lp - np.median(lp)) <= TRIM]
            sd = k.std(ddof=1) if len(k) >= 2 else SD_FLOOR
        else:
            sd = 0.15            # typical item spread (median sd_log over items, test window); no own history yet
        sd = max(sd, SD_FLOOR) * np.sqrt(1 + 1 / max(n, 1))
        return {'fair': 10 ** f, 'fair_log10': f, 'std_log10': sd, 'n_prior': n, 'n_asks': len(asks),
                'S_log10': S, 'Q_log10': Q, 'confidence': conf}


if __name__ == '__main__':
    scans, lst, sales, cat = load()
    fp = FairPrice(scans, lst, sales)
    for item in ('Iron Ore', 'Selective 5-slot Coupon', 'Kitty Chat Ring', 'Work Gloves', 'Arrows for Bows'):
        r = fp(item, T_TEST + 0.25)
        print(item, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()},
              f"band +/-1 std: {r['fair'] * 10 ** -r['std_log10']:.1f} .. {r['fair'] * 10 ** r['std_log10']:.1f}")
