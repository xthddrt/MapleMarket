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


STACK_HELD = 3   # (the rule before 2026-10-14: a stat scroll decided as if 3 of it were held; kept for the research code)

# THE BUY TRIGGER for two money accounts (owner, 2026-10-14; research/two_accounts/: the replay of the real traded deals
# with one 18-slot store at a time, swaps and an optional extra scraper; the owner dropped the sale-speed term as
# over-fitting): a unit is bought when what it nets at our store pays a fixed charge for its store slot plus a return
# on the mesos it ties up:
#     margin = 0.97 x store_price(fair) - price  >=  A + k x price,   and price <= cap x fair (0.75)
#     (price <= CAP x fair, 0.80 since 2026-10-14)
#     A = A_PIECE (an NX piece) or A_SCROLL_UNIT (each stat-scroll unit);  k = K_REF x (M_REF / M) ^ M_POWER, never below
#     K_REF (a looser k at more mesos was not shown to pay: re-test before letting it fall).
# Best single fixed rule in the replay over both periods, with and without the extra scraper. Same answer on every PC.
K_REF = 0.20
M_REF = 1_000_000
M_POWER = 0.6
A_PIECE = 9_000
A_SCROLL_UNIT = 2_000
CAP = 0.80     # never above CAP x fair (owner, 2026-10-14: 0.80, was 0.75, so the trigger's own limit, up to ~76% of fair
               # for dear scrolls at 1M, isn't cut off; the feed's mesos_filter cap is the older rule's)


def k_of(M):
    """The minimum return per mesos paid at trading mesos M (higher when mesos are short; never below K_REF)."""
    M = max(float(M or M_REF), 1.0)
    return max(K_REF, K_REF * (M_REF / M) ** M_POWER)


def is_buy(mf, stackable, fair, price, M):
    """True if one unit at this price is a buy (the trigger above)."""
    if not fair or fair <= 0 or price <= 0 or price > CAP * fair:
        return False
    return margin(mf, fair, price) >= (A_SCROLL_UNIT if stackable else A_PIECE) + k_of(M) * price


def limit_price(mf, stackable, fair, M):
    """The highest price per unit the trigger buys at (0: never)."""
    a = A_SCROLL_UNIT if stackable else A_PIECE
    return max(0.0, min(CAP * fair, ((1 - mf["fee"]) * store_price(fair, mf["loc"]) - a) / (1 + k_of(M))))


def units_trigger(mf, stackable, qty, fair, price, M):
    """THE BUY DECISION (every PC, the money account and the ones sending orders alike): the units of an offer to buy.
    An NX piece: 1 if it's a buy. A stat scroll: the WHOLE offer if one unit is a buy (owner, 2026-10-12: "there should be
    no limit"; only our mesos limit it, buyer.on_page)."""
    if not is_buy(mf, stackable, fair, price, M):
        return 0
    return int(qty) if stackable else 1


def units_any_stack(mf, stackable, qty, fair, price, M):
    """For a PC that doesn't hold the stock (it sends buy orders): the most units the rule would buy at any stack size
    the money account might hold (0 .. s_max - 1). The money account decides again with its own stack."""
    if not stackable:
        return units(mf, False, qty, fair, price, 0, M)
    return max(units(mf, True, qty, fair, price, s0, M) for s0 in range(mf["s_max"]))


def describe(mf, M):
    """One line for logs: the trigger's numbers at M."""
    return f"M {M:,.0f}: k {k_of(M):.3f}, A {A_PIECE:,} a piece / {A_SCROLL_UNIT:,} a scroll unit"
