"""The buy rule by trading mesos (owner, 2026-10-12): which offers of the traded items (stat scrolls, NX) to buy and how
many units, for the mesos we trade with and one store's slots. The derivation, the measurements and the evidence are in
research/optimize/mesos_filter.py; the feed carries the parameters (meta "mesos_filter", research/optimize/export_feed.py).

    margin m = (1 - fee) x store_price(fair) - price     (what a unit really nets when our store sells it: loc x fair,
                                                         loc 0.94 (fair - 6%), rounded down to the store's ...99 /
                                                         ...999 price)
    a piece (doesn't stack):  buy 1 iff  m >= (MU + NU x price) x (D + h_piece)
    a stackable item, s0 units of it held:  the u units (u <= the offer, s0 + u <= s_max) that maximize
        u x m - MU x (H[s0 + u] - H[s0] + (D if s0 == 0)) - NU x u x price x (D + H[s0 + u]),   bought when > 0
    never above cap x fair.
    MU(M) = mu_hi x M / (M + M_half)  (mesos per store slot-hour),  NU(M) = nu_ref x (1,000,000 / M)^alpha  (per
    mesos-hour), M = the trading mesos (cash + stock at cost), capped at m_cap.
h_piece = hours a piece takes to sell, H[s] = hours a stack of s holds its slot, D = hours from the buy to the listing.
"""


def mu_nu(M, mf):
    """(MU, NU) for trading mesos M."""
    th = mf["theta"]
    M = min(max(float(M), 1.0), mf["m_cap"])
    return th["mu_hi"] * M / (M + th["M_half"]), th["nu_ref"] * (1e6 / M) ** th["alpha"]


def store_price(fair, loc):
    """Our store's price for an item at fair (owner, 2026-10-12): loc x fair (fair less 6%; was 10%), rounded DOWN to a
    price ending in as many 9s as it has digits less 2 (fair 47,682 -> 44,821 -> 43,999; 6,377 -> 5,994 -> 5,899;
    800 -> 749); under 100, the whole mesos. The one definition: store.sell_price lists at it, margin() counts it."""
    p = int(fair * loc)
    nines = len(str(p)) - 2
    if nines < 1:
        return max(1, p)
    step = 10 ** nines
    return (p + 1) // step * step - 1


def margin(mf, fair, price):
    """What a unit nets when our store sells it, after the fee: at the store's real price (rounded down; loc x fair
    exactly overstates it by up to ~2% of fair, e.g. 43,999 for a fair of 47,682 is 0.923 x fair; 2026-10-12)."""
    return (1 - mf["fee"]) * store_price(fair, mf["loc"]) - price


def units(mf, stackable, qty, fair, price, s0, M):
    """Units of an offer of qty units at price each (fair: the item's fair) to buy, s0 units of it held."""
    if not fair or fair <= 0 or price <= 0 or price > mf["cap"] * fair:
        return 0
    m = margin(mf, fair, price)
    if m <= 0:
        return 0
    mu, nu = mu_nu(M, mf)
    D = mf["D"]
    if not stackable:
        h = mf["h_piece"]
        return 1 if m >= (mu + nu * price) * (D + h) else 0
    H = mf["H"]
    s0 = max(0, int(s0))
    room = min(int(qty), mf["s_max"] - s0)
    best_u, best_v = 0, 0.0
    h0 = H[s0] - (D if s0 == 0 else 0.0)       # (a new stack holds its slot from the buy: D + H)
    for u in range(1, room + 1):
        hu = H[s0 + u]
        v = u * m - mu * (hu - h0) - nu * u * price * (D + hu)
        if v > best_v:
            best_u, best_v = u, v
    return best_u


STACK_HELD = 3   # owner, 2026-10-12: every stat scroll is decided as if 3 of it were held ("use the scroll 3 held as
                 # initial trigger ... no more dynamic how many scroll you have with a count"): the same answer on every
                 # PC, no stock count; at 0 held the first unit paid for a whole slot and good single scrolls were left


def units_trigger(mf, stackable, qty, fair, price, M):
    """THE BUY DECISION (every PC, the money account and the ones sending orders alike): the units of an offer to buy.
    A stat scroll: one unit decided as if STACK_HELD of it were held; when it's a buy, the WHOLE offer (owner,
    2026-10-12: "there should be no limit": scrolls stack to 100; only our mesos limit it, buyer.on_page). An NX piece
    as before."""
    if not stackable:
        return units(mf, False, qty, fair, price, 0, M)
    return int(qty) if units(mf, True, 1, fair, price, STACK_HELD, M) >= 1 else 0


def units_any_stack(mf, stackable, qty, fair, price, M):
    """For a PC that doesn't hold the stock (it sends buy orders): the most units the rule would buy at any stack size
    the money account might hold (0 .. s_max - 1). The money account decides again with its own stack."""
    if not stackable:
        return units(mf, False, qty, fair, price, 0, M)
    return max(units(mf, True, qty, fair, price, s0, M) for s0 in range(mf["s_max"]))


def describe(mf, M):
    """One line for logs: MU, NU at M."""
    mu, nu = mu_nu(M, mf)
    return f"M {M:,.0f}: MU {mu:,.0f}/slot-h, NU {nu:.4f}/mesos-h"
