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


MAX_ROUND_CUT = 0.05   # the store price's rounding down to ...9s takes at most this off loc x fair (owner, 2026-10-16:
                       # "sales price rounding can't drop vs fair * discount more than 5% or so")


def store_price(fair, loc):
    """Our store's price for an item at fair (owner, 2026-10-12): loc x fair (fair less 6%; was 10%), rounded DOWN to a
    price ending in as many 9s as it has digits less 2 (fair 47,682 -> 44,821 -> 43,999; 6,377 -> 5,994 -> 5,899;
    800 -> 749); where that would cut more than MAX_ROUND_CUT, down to a price whose 3rd digit is 4 or 9 instead
    (108,712 -> 104,999, not 99,999; 16,920 -> 16,499, not 15,999); under 100, the whole mesos. The one definition: store.sell_price lists at it, margin() counts it."""
    p = int(fair * loc)
    nines = len(str(p)) - 2
    if nines < 1:
        return max(1, p)
    step = 10 ** nines
    out = (p + 1) // step * step - 1
    if out < p * (1 - MAX_ROUND_CUT):   # (cut more than MAX_ROUND_CUT: down to a 3rd digit of 4 or 9 instead, owner
        step //= 2                     #  2026-10-16: "like 3 digits but the 3rd must be a 4 or a 9": Gloves Magic Attack
        out = (p + 1) // step * step - 1   # Scroll: Greater 115,406 x 0.942 = 108,712 was 99,999 (-8%), now 104,999;
    return out                             # a step of half the 9s' always cuts under 5%)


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

# THE BUY TRIGGER (owner, 2026-10-16; was 2026-10-14's, see below): a unit is bought when what it nets at our store pays
# for the store slot it will hold plus a return on the mesos it ties up:
#     margin = 0.97 x store_price(fair) - price  >=  slot charge + K_REF x price,   and price <= CAP x fair
#     slot charge = A x [1 + (sqrt(M / M_ANCHOR) - 1) x max(0, 1 - fair / FAIR_TAPER)]
#     A = A_SCROLL_UNIT (each stat-scroll unit) or A_PIECE (an NX piece), the charges at M_ANCHOR; M = the trading
#     mesos. More mesos -> a higher charge, but only for items under FAIR_TAPER fair and in proportion to how far
#     under (owner, 2026-10-16: "if i increase it from 3M to 4M ... the 100k+ doesn't require higher discount to buy.
#     but the 100k or less will have more discounts needed ... and more discounts needed the lower fair value it is";
#     "consistent with the scrolls"): a slot holding a 100k+ item already earns well.
# First principles (owner: "the relationship that discounts needed increase as total meso goes up should be a result of
# the formulation. in no way does it make sense for you to be more incentivize to buy low fair price scrolls as you have
# more mesos to allocate"): two scarce things. Capital: every mesos paid must earn K_REF, whatever M. Store slots: a
# unit holds a slot for hours whatever its price (our stores and the market sell about the same units per slot-hour at
# any price), a fixed charge per unit, so cheap items need deep discounts; more mesos -> more stock for the same 36
# slots -> a slot-hour is worth more -> the charge grows with M (as its square root: more stock mostly displaces the
# weakest listings). So the discount needed falls as fair rises and rises as M rises, most for cheap items.
# Was (2026-10-14): A fixed, k = 0.20 x (1M / M)^0.6, never below 0.20 (looser with more mesos).
K_REF = 0.20
M_ANCHOR = 2_000_000   # A_PIECE / A_SCROLL_UNIT are the slot charges at this M (the 2026-10-14 trigger's at 2M exactly)
SLOT_POWER = 0.5
FAIR_TAPER = 100_000   # at or over this fair the slot charge doesn't grow with the mesos (owner, 2026-10-16)
A_PIECE = 9_000
A_SCROLL_UNIT = 2_000
CAP = 0.80     # never above CAP x fair (owner, 2026-10-14: 0.80, was 0.75)
ALWAYS_BUY = 0.35   # at or under ALWAYS_BUY x fair (65% off) always a buy, whatever the fair and M (owner, 2026-10-16:
                    # "lets limit it to 65%. so any fair, if it is 65% discount to fair we buy it no matter what")


def k_of(M):
    """The return demanded per mesos paid: K_REF at any trading mesos (owner, 2026-10-16)."""
    return K_REF


def slot_charge(stackable, M, fair):
    """The slot charge per unit at trading mesos M for an item at this fair: A x [1 + (sqrt(M / M_ANCHOR) - 1) x
    max(0, 1 - fair / FAIR_TAPER)], A = A_SCROLL_UNIT or A_PIECE (owner, 2026-10-16; was: a scroll unit's
    A_SCROLL_UNIT x sqrt(M / M_ANCHOR) at any fair, an NX piece's A_PIECE at any M)."""
    M = max(float(M or M_ANCHOR), 1.0)
    taper = max(0.0, 1.0 - float(fair or 0) / FAIR_TAPER)
    return (A_SCROLL_UNIT if stackable else A_PIECE) * (1.0 + ((M / M_ANCHOR) ** SLOT_POWER - 1.0) * taper)


# THE FACTORS (owner, 2026-10-17, OWNER_DECISIONS 27: "implement this buying and selling factor into our production
# runners"): the simple LP's buy factor b(fair) and list factor r(fair) per kind (research/optimize/refresh_factors.py,
# the website's Factors tab), carried by the feed (meta "factors": 13 anchors per kind on log fair). When the feed has
# them they decide: buy at or under b(fair) x fair (no 0.80 cap, no 0.35 floor: owner, 2026-10-17); an item whose fair
# is below the kind's first anchor is not bought (not worth a slot); above the last anchor, the last value. Without
# them, the trigger below as before.
def factor(factors, kind, fair, var):
    """b or r at this fair from the feed's factors (kind 'nx' or 'scroll'), straight lines on log fair between the
    anchors; None below the first anchor (or no factors)."""
    import math
    t = (factors or {}).get("anchors", {}).get(kind)
    if not t or not fair or fair <= 0:
        return None
    xs, ys = t["fair"], t[var]
    if fair < xs[0]:
        return None
    if fair >= xs[-1]:
        return float(ys[-1])
    lf = math.log10(fair)
    for i in range(1, len(xs)):
        if fair < xs[i]:
            x0, x1 = math.log10(xs[i - 1]), math.log10(xs[i])
            return float(ys[i - 1] + (ys[i] - ys[i - 1]) * (lf - x0) / (x1 - x0))
    return float(ys[-1])


def is_buy(mf, stackable, fair, price, M):
    """True if one unit at this price is a buy (the factors when the feed has them, else the trigger above)."""
    if (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return b is not None and price > 0 and price <= b * fair
    if not fair or fair <= 0 or price <= 0 or price > CAP * fair:
        return False
    if price <= ALWAYS_BUY * fair:   # (65% off: a buy, however deep the discount the trigger asks of a cheap item)
        return True
    return margin(mf, fair, price) >= slot_charge(stackable, M, fair) + k_of(M) * price


def limit_price(mf, stackable, fair, M):
    """The highest price per unit the trigger buys at (never under ALWAYS_BUY x fair); with the factors, b(fair) x
    fair (0: below the model's range)."""
    if (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return 0.0 if b is None else b * fair
    a = slot_charge(stackable, M, fair)
    return max(ALWAYS_BUY * fair, min(CAP * fair, ((1 - mf["fee"]) * store_price(fair, mf["loc"]) - a) / (1 + k_of(M))))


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
    return (f"M {M:,.0f}: k {k_of(M):.3f}, slot charge {slot_charge(False, M, 0):,.0f} a piece / "
            f"{slot_charge(True, M, 0):,.0f} a scroll unit at the cheapest, {A_PIECE:,} / {A_SCROLL_UNIT:,} at "
            f"{FAIR_TAPER:,}+ fair")
