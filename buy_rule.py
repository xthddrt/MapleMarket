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


LIST_AT = 0.99   # our store lists at this x fair, rounded down (store.sell_price; owner, 2026-12-01: "lets update our selling
                 # logic it is now 1% discount rounded down 3 digits + 999s"; was 0.98 from 2026-11-25, "lets do 2% under fair
                 # and lets do rounded down to 9s with 3 leading digits", then 2, then 3 again on 2026-11-27, store_price).
                 # Why 1%: 2 million single-unit rows, 2026-11-11 to 12-01, by price / fair in 1% steps: a row at 0.98-0.99
                 # sells as fast as one at 0.97-0.98 (middle hours: scrolls 1.9 against 1.8, NX 1.8 against 1.7, Etc 1.6
                 # against 1.8); just under fair NX takes 2.7 h, and right over fair every kind falls off (2.4-3.9 h).
                 # research/sell_price/README.md: the cliff at fair, in coarser steps)


def store_price(fair, loc):
    """Our store's price for an item at fair: loc x fair ROUNDED DOWN to 3 leading digits followed by 9s, every price
    (owner, 2026-11-27: "right now we do 2 digits before 9s. i want 3 now"; was 2 leading digits 2026-11-25 to 11-27,
    3 from 2026-10-17 to 11-25): 188,600 -> 187,999; 1,880,000 -> 1,879,999; 47,682 -> 47,599; 5,996 -> 5,989;
    2,809 -> 2,809; under 1,000, the whole mesos. Always down (owner, 2026-11-16). The one definition:
    store.sell_price lists at it, margin() counts it."""
    p = int(fair * loc)
    step = 10 ** max(len(str(p)) - 3, 0)
    if step == 1:
        return max(1, p)
    return (p + 1) // step * step - 1          # (the nearest such price at or under p)


def margin(mf, fair, price):
    """What a unit nets when our store sells it, after the fee: at the store's real price (rounded down; loc x fair
    exactly overstates it by up to ~2% of fair, e.g. 43,999 for a fair of 47,682 is 0.923 x fair; 2026-10-12)."""
    return (1 - mf["fee"]) * store_price(fair, mf["loc"]) - price


def list_profit(fair, price, units=1):
    """What units bought at price each bring when our store sells them at its real list price (store_price at LIST_AT:
    LIST_AT under fair, rounded down), after the fee: the expected profit logged with a buy and sent with an order (owner,
    2026-11-28: "Only fix the profit"; it was counted at fair, ~4% high). The bids stay on fair; margin() is the old
    rules' own (SAVED's loc 1.0) and decides nothing under USE_S_CURVE."""
    return units * ((1 - SAVED["fee"]) * store_price(fair, LIST_AT) - price)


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
K_REF = 0.20   # (owner, 2026-10-17 evening: 20%, OWNER_DECISIONS 39; 10% from the afternoon, decisions 32-33; 20% before that)
M_ANCHOR = 2_000_000   # A_PIECE / A_SCROLL_UNIT are the slot charges at this M (the 2026-10-14 trigger's at 2M exactly)
SLOT_POWER = 0.5
FAIR_TAPER = 100_000   # at or over this fair the slot charge doesn't grow with the mesos (owner, 2026-10-16)
A_PIECE = 15_000        # (owner, 2026-10-17 afternoon, OWNER_DECISIONS 33: NX 15,000, scroll 6,000, with K_REF 0.10; first
A_SCROLL_UNIT = 6_000   #  12,000 / 5,000, decision 32. The morning's 25,000 / 10,000 and 0.20 bought 7 of the 34,066
#                          offers seen 00:00-12:15 with the stores near empty. Those came from our 3 stores' sales, 10-12 to 10-17, bt_store_sales.py: a slot-hour
#                          earns ~3,350; an NX piece holds its slot ~7.8 h, a scroll unit ~2.8 h; with empty slots that's
#                          too dear. Before: 9,000 / 2,000)
A_SCROLL_LESSER = 3_000   # a Lesser stat scroll's unit (owner, 2026-10-18, OWNER_DECISIONS 46: "split lesser scrolls out as
#   another slot hour price. and give it 3k instead of the 6k everything else has": our 3 stores' sales, all history,
#   research/optimize/slot_charge_by_grade.py: a Lesser unit holds a slot 1.4-1.8 h, Greater 2.8-3.1, Intermediate 3.1-3.9)
CAP = 0.80     # never above CAP x fair (owner, 2026-10-14: 0.80, was 0.75)
SIGMA_BUY = -4.0   # owner, 2026-11-16: "-4 and 0.8 or less AND 0.65 or less. and that is also buy trigger" (2026-11-15:
                   # -3.0, "sigma -3 and 0.8 or better. instead of -4"; 2026-10-17,
                   # OWNER_DECISIONS 38: -4.0, "always buy all items if they are -4 standard deviations or
                   # less than fair price"): an offer whose log10(price / fair) / sigma_log10 is at or below this is a buy,
                   # whatever the margin, the slot charge, the cushion or the cap (the item checks stay: the buy list, 10+
                   # known sales, NX tradable after a transaction, our mesos). None: off
SIGMA_BUY_MAX_RATIO = 0.75   # owner, 2026-11-17: "-4std and 0.75" (2026-11-15: 0.80, "you must buy if -4 std should be -4std AND atleast 0.8 or less of
                             # fair" (0.8, not 0.85: the owner's choice when asked): the SIGMA_BUY trigger also needs the
                             # price at or under this x fair (an item with a tight sigma reaches SIGMA_BUY sd only a
                             # little under fair). None: SIGMA_BUY sd alone
RATIO_BUY = 0.65   # owner, 2026-11-16: "... AND 0.65 or less" (2026-11-15: 0.70, "you must buy if 0.7 or less of fair
                   # instead of the 0.6"; 2026-10-17: 0.60, "if
                   # price/fair is 0.6 or less then you automatically buy the item as well"): an offer at or under RATIO_BUY
                   # x fair is a buy, whatever the margin, the slot charge, the cushion or the cap; the same item checks as
                   # SIGMA_BUY stay. None: off
# THE SAVED BUY PARAMETERS (owner, 2026-10-17: "no fall back on any old rules, we only use the parameters discussed. but
# we will save one and update at my manual request"): the buyer decides with these and the constants above (CAP, K_REF,
# A_PIECE, A_SCROLL_UNIT) only; never with parameters from the feed, and with none no item is bought. The list price
# assumed for the margin is LOC x fair (our store's room factor ~0.97 x the 5% list discount, store.LIST_EXTRA). An item
# is bought only once MIN_SALES of its sales are known (its fair needs them). Change these only at the owner's request.
SAVED = {"rule": "mesos", "fee": 0.03, "loc": 1.0, "trading_mesos": 4_000_000}   # (trading_mesos: logs only now)
# (loc 1.0: owner, 2026-11-16, "we are no longer going to sell at a discount": our store lists at fair, rounded down
#  (store_price); was 0.92, the room factor ~0.97 x the 5% list discount)
MIN_SALES = 10
# (ALWAYS_BUY, 0.35 x fair always a buy: removed, owner 2026-10-17: "remove the 0.35 floor. We will just not buy some
#  items")
USE_FACTORS = False   # the LP's factors (feed meta "factors") decide buying and listing: off, owner 2026-10-17 ("lets go
                      # back to the pre LP formulation"); the Factors tab keeps showing them


def k_of(M):
    """The return demanded per mesos paid: K_REF at any trading mesos (owner, 2026-10-16)."""
    return K_REF


def is_lesser(name):
    """True for a Lesser stat scroll, by its game name ("Dagger Attack Scroll: Lesser")."""
    return bool(name) and str(name).rstrip().endswith(": Lesser")


def slot_charge(stackable, M, fair, name=None):
    """The slot charge per unit: A_SCROLL_LESSER a Lesser stat scroll's unit (name: the item's game name), A_SCROLL_UNIT
    any other scroll's, A_PIECE an NX piece; the same at any mesos and fair (owner, 2026-10-17: "drop it": the
    sqrt(M / M_ANCHOR) growth under FAIR_TAPER fair is gone; A is measured from our store, a slot-hour's earnings x the
    hours a unit holds the slot, which already reflects how scarce slots are). M and fair: kept for the callers. A name
    not known (or cut short): the scroll charge (the dearer one)."""
    if not stackable:
        return float(A_PIECE)
    return float(A_SCROLL_LESSER if is_lesser(name) else A_SCROLL_UNIT)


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


def sd_below(fair, price, sigma):
    """How many standard deviations the price is from fair (log10(price / fair) / sigma_log10; negative: below), or None."""
    import math
    try:
        if fair and fair > 0 and price and price > 0 and sigma and sigma > 0:
            return math.log10(price / fair) / sigma
    except (TypeError, ValueError):
        pass
    return None


def sigma_buy(fair, price, sigma):
    """True if the price is SIGMA_BUY standard deviations or more below fair (OWNER_DECISIONS 38) and at or under
    SIGMA_BUY_MAX_RATIO x fair (owner, 2026-11-15)."""
    z = sd_below(fair, price, sigma) if SIGMA_BUY is not None else None
    return (z is not None and z <= SIGMA_BUY
            and (SIGMA_BUY_MAX_RATIO is None or price <= SIGMA_BUY_MAX_RATIO * fair))


def ratio_buy(fair, price):
    """True if the price is at or under RATIO_BUY x fair (owner, 2026-10-17)."""
    return bool(RATIO_BUY is not None and fair and fair > 0 and price and price > 0 and price <= RATIO_BUY * fair)


# THE S-CURVE TRIGGER, THE LIVE BUY RULE (owner, 2026-11-19: "now i want you to adjust the live buyers logic to this S curve
# trigger exactly"; OWNER_DECISIONS 56): a unit is a buy when its price is at or under fair x share(fair),
#     share = floor + (S_CEILING - floor) / (1 + (half_way / fair) ^ steepness)
# with S_CEILING for both kinds and (floor, half-way fair, steepness) per kind: a stackable (a stat scroll unit) or not
# (an NX piece; stars / bullets, one set a slot). The Deviation tab's rule, the same numbers: the fit of 2026-11-19
# (research/optimize/fit_bid_scurve.py; research/optimize/DEVIATION_SCURVE.md). The tab's Refit changes the website's
# numbers only; these change at the owner's request ("we will save one and update at my manual request", 2026-10-17).
# It replaces the margin rule (slot charge, K_REF, CAP), SIGMA_BUY and RATIO_BUY, kept below for USE_S_CURVE = False.
# The item checks stay (the buy list, MIN_SALES known sales, NX tradable after a transaction, our mesos).
USE_S_CURVE = False   # (the live rule until 2026-12-01; THE N / (N + A) - C RULE below replaces it, USE_NAC)
# (Refit 2026-11-27 at the cheapest 2% of the mesos, fitted UNDER THE CAP, owner: "i like the fit of C: fit with the cap
#  in the fit. at 2%. please update all the buy trigger codes and website and everything with that new fit" (OWNER_DECISIONS
#  62; research/optimize/scurve_cap_fit.py): every offer is bought at or under min(S_CEILING, the kind's S), S's floor, top,
#  half-way and steepness all fitted, on every lot of the kind, for the capped curve itself (the mesos-weighted pinball loss
#  of min(S, 0.80) at 2%). Owner: "assume that i will never buy an item unless price/fair is 0.8 or less". Of the three ways
#  tried (fit then cap; drop the lots over 0.8 then fit: bids near 0; fit under the cap) this one fits the rule we run.
#  Replay of 15.7 days: stackable 532 buys, +14.10M (the 2% fit before: 558, +14.22M); non-stackable 351, +12.70M (135,
#  +9.20M), the same 0.44M lost. Was, from 07:51 that day, the 2% fit with ceiling 0.80 and floors set: (0.20, 9,700, 1.91),
#  (0.50, 126,800, 3.96); the 1.5% fit (0.20, 12,600, 1.50), (0.50, 147,000, 2.37); the 1% fit of 2026-11-26 (0.20,
#  21,000, 0.96), (0.50, 318,700, 1.35); before that ceiling 0.75, (0.25, 20,000, 0.93), (0.50, 78,800, 0.67).)
S_CEILING = 0.80   # the cap: never a bid over this x fair (both kinds)
S_CURVE = {True: (0.28, 10_900, 1.62),     # stackable: floor, half-way fair, steepness
           False: (0.74, 587_300, 2.44)}   # not stackable
S_TOP = {True: 0.81, False: 0.88}          # each S's own top (its upper bound before the cap)
# THE ETC S-CURVE (owner, 2026-11-30: "The S-curve parameters to use is the one we just fitted for ETC items 2% one"): the
# owner's Etc items (trade_items.ETC_IDS) are bought at or under min(S_CEILING, this S) x fair, a stackable's minimum fair
# as any other's. The same fit as the live curves (scurve_cap_fit.py: the mesos-weighted 2% pinball loss of min(S, 0.80),
# floor, top, half-way and steepness all fitted) on every sale and the cheapest quarter of each item's offers under fair
# of the 122 stackable Etc items with 10+ sales, 2026-11-11 to 11-30 (299,847 sales, 44,139 offers, against the Fair
# tab's fair just before each; lots under 10% of fair left out as errors: Mushroom Spore's fair read Mushmom Spore's).
# 68% of fair on cheap items, 74% at 29,000, 80% (the cap) from about 100,000.
S_CURVE_ETC = (0.6812, 28_698, 2.992)      # floor, half-way fair, steepness
S_TOP_ETC = 0.8061


# A STACKABLE'S MINIMUM FAIR (owner, 2026-11-26: "for stackables the minimum is 10k. and nonstackables is 40k which is what
# it already is"; OWNER_DECISIONS 57): a stackable under this fair is never a buy, whatever its price. Under 10k the rule
# made about 19 shop visits a day for 74k at our list, single units all, each visit closing our store for 1.7 minutes
# (research/optimize/stackable_floor/README.md). A piece's minimum is the buyer's (buyer.PIECE_MIN_FAIR, 40,000).
# Gone with the N / (N + A) - C rule (owner, 2026-12-01, the agreed approach: "no S-curve, no least fair"): a cheap
# item now has to clear C, the least a lot must earn, instead (was 10,000 a stackable, 40,000 a piece, 2026-11-26 to 12-01).
STACK_MIN_FAIR = 0
PIECE_MIN_FAIR = 0        # (the buyer's and the Deviation tab's one number; equipment's own: equip_feed.MIN_FAIR, 0 too)


def s_curve(stackable, item_id=None):
    """(floor, top, half-way fair, steepness) of the S-curve an item is bought on: the Etc curve for the owner's Etc items
    (trade_items.ETC_IDS), else the kind's (stackable or not)."""
    import trade_items
    if trade_items.is_etc(item_id):
        lo, mid, g = S_CURVE_ETC
        return lo, S_TOP_ETC, mid, g
    lo, mid, g = S_CURVE[bool(stackable)]
    return lo, S_TOP[bool(stackable)], mid, g


def s_share(stackable, fair, item_id=None):
    """The S-curve's bid / fair at this fair (0 with no fair): the kind's S (the Etc curve for an item of
    trade_items.ETC_IDS), never over S_CEILING."""
    if not fair or fair <= 0:
        return 0.0
    lo, top, mid, g = s_curve(stackable, item_id)
    return min(S_CEILING, lo + (top - lo) / (1 + (mid / fair) ** g))


# A NEW NX ITEM'S FAIR, CUT FOR THE TRIGGER (owner, 2026-11-25: "new nx items tend to have fair prices that start high
# right when everyone wants them and drift lower within 12 hours to 24 hours drastically"; "any nx item never seen sold
# before should be considered this way with how we have discount them for buy trigger"): the trigger decides an NX item
# first seen h hours ago by fair x (1 - NEW_NX_CUT x 0.5 ^ (h / NEW_NX_HALF_H)): half the fair at first sight, 75% of
# it at 12 h, 87.5% at 24 h, 97% at 48 h. The fair is right for the item's next sale; it is the price a day later,
# when we sell, that it overstates (by 29% in an item's first 3 hours, 10% at 12-24 h, nothing after 96 h: the release
# of 2026-11-18, whose 99 triggers in its first 96 h were 44% still a buy by the fair a day later; 68% with this cut,
# the older items' 69%). The trigger only: what we list at and the logs' fair are the feed's; stat scrolls as before.
NEW_NX_CUT = 0.5       # the share taken off at first sight
NEW_NX_HALF_H = 12.0   # hours in which the cut halves
NEW_NX_DATA_DAYS = 3   # an item first seen in our data's first days was traded all along (we had no data yet): not new


def first_seen_new(first_seen_ms, data_first_ms):
    """When a new item was first seen (ms), or None for one that isn't new as far as our data tells: first seen in
    the data's first NEW_NX_DATA_DAYS days (the pricing feed's first_seen_ms, the Deviation tab's cut)."""
    if not first_seen_ms or data_first_ms is None or first_seen_ms <= data_first_ms + NEW_NX_DATA_DAYS * 86_400_000:
        return None
    return first_seen_ms


def new_nx_share(first_seen_ms, at_ms):
    """The share of a new NX item's fair the trigger decides by at at_ms (1.0: not a new item)."""
    if not first_seen_ms:
        return 1.0
    return 1 - NEW_NX_CUT * 0.5 ** (max(0.0, (at_ms - first_seen_ms) / 3_600_000) / NEW_NX_HALF_H)


def trigger_fair(row, now_ms=None):
    """The fair the trigger decides a feed row by: the row's, cut for an NX item first seen lately (the feed's
    first_seen_ms; none: an item we have known all along, or a feed made before 2026-11-25)."""
    import time
    if row.get("kind") != "NX piece" or row.get("group", "NX") != "NX" or not row.get("fair"):
        return row.get("fair")   # (stars and bullets are an "NX piece" too, sold one a set: not NX; the feed's group)
    return row["fair"] * new_nx_share(row.get("first_seen_ms"), now_ms or time.time() * 1000)


# THE BUY RULE, N / (N + A) - C (owner, 2026-12-01: "Yes, build it", the agreed approach of
# research/equip_scrolled/assess_2026-11-30_scurve/FINAL_APPROACH.md, replacing the S-curves of 2026-11-19 to 12-01): a lot
# of u units at p each is a buy when
#     u x (RULE_CAP x fair x N / (N + A) - p) >= C
# fair: the trigger's fair (trigger_fair: a new NX item's cut); N: the item's sales, each weighing half as much every
# RULE_HALF_D days (the feed's n4; equipment: its identical copies', equip_feed.price); A and C per kind, C per setup (one
# account or two: ACCOUNTS). Every number from the refit (FINAL_APPROACH.md section 4): A, what 3 offers in 4 at least
# brought back of fair by N (the 25th percentile); C, the fewest buy trips keeping 95% of the most gained in the replay
# of the store(s), each kind beside the others' picks. Replay of 11-11 to 11-27 (16.2 days): one account 45 trips a day,
# +45.16M; two accounts 84, +51.36M; the S-curves 55, +33.58M. Change only at the owner's request (a refit).
USE_NAC = True
RULE_CAP = 0.80          # never a bid over this x fair
RULE_HALF_D = 4.0        # N's half-life in days
RULE_A = {"scroll": 30, "nx": 4, "etc": 0, "equip": 5}
RULE_C = {1: {"scroll": 6_000, "nx": 2_000, "etc": 4_000, "equip": 8_000},      # one account: one store of 18 slots
          2: {"scroll": 4_000, "nx": 250, "etc": 1_000, "equip": 4_000}}       # two: both stores open (C prices store room)
ACCOUNTS = 1             # the stores we sell from now: which C
# middle hours a listing at 0.99 x fair takes to sell = c x N^-b by kind (the 50/50 of the market's curve and ours, the
# refit's step 3): the store's choice of what takes its slots, the most profit an hour first (store.plan)
SALE_HOURS = {"scroll": (26.33, 0.510), "nx": (4.65, 0.227), "etc": (169.35, 0.784), "equip": (17.85, 0.479)}


def rule_kind(stackable, item_id=None):
    """The rule's kind of an item: 'etc' (the owner's Etc items, trade_items.ETC_IDS), 'scroll' (any other stackable),
    'nx' (an NX piece, stars and bullets); equipment is 'equip' (equip_feed.decide)."""
    import trade_items
    return "etc" if trade_items.is_etc(item_id) else "scroll" if stackable else "nx"


def rule_share(kind, n):
    """N / (N + A) of the kind (1 when A is 0); None without N."""
    if n is None:
        return None
    a = RULE_A[kind]
    return 1.0 if a <= 0 else max(0.0, float(n)) / (max(0.0, float(n)) + a)


def rule_bid(kind, fair, n, units=1, accounts=None):
    """The highest price each that makes a lot of `units` a buy (0: none; no N or no fair: 0)."""
    sh = rule_share(kind, n)
    if sh is None or not fair or fair <= 0 or units <= 0:
        return 0.0
    return max(0.0, RULE_CAP * fair * sh - RULE_C[accounts or ACCOUNTS][kind] / units)


def lot_buy(kind, fair, n, units, price, accounts=None):
    """True if a lot of `units` at `price` each is a buy: units x (RULE_CAP x fair x N / (N + A) - price) >= C."""
    sh = rule_share(kind, n)
    return bool(sh is not None and fair and fair > 0 and price and price > 0 and units and units > 0
                and units * (RULE_CAP * fair * sh - price) >= RULE_C[accounts or ACCOUNTS][kind])


def sale_hours(kind, n):
    """Middle hours a listing at 0.99 x fair takes to sell (SALE_HOURS; N under 1 taken as 1)."""
    c, b = SALE_HOURS[kind]
    return c * max(1.0, float(n or 0.0)) ** -b


def is_buy(mf, stackable, fair, price, M, sigma=None, name=None, item_id=None, n=None, units=1):
    """True if one unit at this price is a buy: at or under the S-curve's bid (item_id: the Etc curve for an item of
    trade_items.ETC_IDS), a stackable only at a fair of STACK_MIN_FAIR or more (USE_S_CURVE). Without it: the factors when
    the feed has them, else the margin trigger above; or, with the item's sigma_log10, SIGMA_BUY standard deviations or
    more below fair; or at or under RATIO_BUY x fair. name: the item's game name (a Lesser scroll's slot charge).
    USE_NAC (the live rule): a lot of `units` at price each by the N / (N + A) - C rule (n: the item's N, the feed's n4;
    None: no buy)."""
    if USE_NAC:
        return lot_buy(rule_kind(stackable, item_id), fair, n, units, price)
    if USE_S_CURVE:
        return bool(fair and fair > 0 and price and price > 0 and price <= s_share(stackable, fair, item_id) * fair
                    and (not stackable or fair >= STACK_MIN_FAIR))
    if sigma_buy(fair, price, sigma) or ratio_buy(fair, price):
        return True
    if USE_FACTORS and (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return b is not None and price > 0 and price <= b * fair
    if not fair or fair <= 0 or price <= 0 or price > CAP * fair:
        return False
    return margin(mf, fair, price) >= slot_charge(stackable, M, fair, name) + k_of(M) * price


def limit_price(mf, stackable, fair, M, name=None, item_id=None, n=None, units=1):
    """The highest price per unit the trigger buys at (0: never a buy): the S-curve's bid (item_id: the Etc curve for an
    item of trade_items.ETC_IDS), 0 for a stackable under STACK_MIN_FAIR (USE_S_CURVE); else with the
    factors (USE_FACTORS), b(fair) x fair (0: below the model's range), else the margin rule's limit. USE_NAC: the
    N / (N + A) - C rule's highest price each for a lot of `units` (n: the item's N)."""
    if USE_NAC:
        return rule_bid(rule_kind(stackable, item_id), fair, n, units)
    if USE_S_CURVE:
        return (s_share(stackable, fair, item_id) * fair if fair and fair > 0 and (not stackable or fair >= STACK_MIN_FAIR)
                else 0.0)
    if USE_FACTORS and (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return 0.0 if b is None else b * fair
    a = slot_charge(stackable, M, fair, name)
    return max(0.0, min(CAP * fair, ((1 - mf["fee"]) * store_price(fair, mf["loc"]) - a) / (1 + k_of(M))))


def units_trigger(mf, stackable, qty, fair, price, M, sigma=None, name=None, item_id=None, n=None):
    """THE BUY DECISION (every PC, the money account and the ones sending orders alike): the units of an offer to buy.
    An NX piece: 1 if it's a buy. A stat scroll or an Etc item: the WHOLE offer if the whole lot is a buy (owner,
    2026-10-12: "there should be no limit"; only our mesos limit it, buyer.on_page). n: the item's N (the feed's n4), the
    N / (N + A) - C rule's (USE_NAC; None: no buy). item_id: an Etc item's own A and C."""
    if not is_buy(mf, stackable, fair, price, M, sigma, name, item_id, n=n, units=int(qty) if stackable else 1):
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
    if USE_NAC:
        return rule_describe()
    if USE_S_CURVE:
        return s_describe()
    return f"M {M:,.0f}: k {k_of(M):.3f}, slot charge {A_PIECE:,} a piece / {A_SCROLL_UNIT:,} a scroll unit"


def s_describe():
    """The S-curve trigger in one line (logs, the Deviation tab's 'Live buyer's rule')."""
    (sl, sm, sg), (nl, nm, ng) = S_CURVE[True], S_CURVE[False]
    return (f"S-curve: bid / fair = the lower of {S_CEILING:g} and floor + (top - floor) / (1 + (half-way / fair)^steepness); "
            f"stackable floor {sl:g}, top {S_TOP[True]:g}, half-way {sm:,.0f}, steepness {sg:g}, only at fair {STACK_MIN_FAIR:,}+; "
            f"non-stackable floor {nl:g}, top {S_TOP[False]:g}, half-way {nm:,.0f}, steepness {ng:g}; "
            f"the owner's Etc items floor {S_CURVE_ETC[0]:g}, top {S_TOP_ETC:g}, half-way {S_CURVE_ETC[1]:,.0f}, "
            f"steepness {S_CURVE_ETC[2]:g}")


def rule_describe():
    """The N / (N + A) - C rule in one line (logs, the tabs)."""
    c = RULE_C[ACCOUNTS]
    return (f"buy a lot of u at p each when u x ({RULE_CAP:g} x fair x N / (N + A) - p) >= C, N the sales weighing half every "
            f"{RULE_HALF_D:g} days; " + "; ".join(f"{k} A {RULE_A[k]:g}, C {c[k]:,}" for k in ("scroll", "nx", "etc", "equip"))
            + f" ({ACCOUNTS} account{'s' if ACCOUNTS > 1 else ''})")


if __name__ == "__main__":
    # self-check of the N / (N + A) - C rule: a scroll lot of 10 at 50,000 on a fair of 100,000 with N 270: 0.80 x 100,000
    # x 270 / 300 = 72,000 a unit, 10 x 22,000 = 220,000 >= 6,000; one unit at 71,000 clears 1,000 < 6,000: no buy
    assert lot_buy("scroll", 100_000, 270, 10, 50_000) and not lot_buy("scroll", 100_000, 270, 1, 71_000)
    assert abs(rule_bid("scroll", 100_000, 270, 10) - (72_000 - 600)) < 1e-6 and rule_bid("scroll", 100_000, None) == 0.0
    assert rule_share("etc", 0) == 1.0 and not lot_buy("nx", 100_000, None, 1, 1)   # (Etc's A 0; no N: no buy)
    assert units_trigger(SAVED, True, 10, 100_000, 50_000, 0, n=270) == 10 and units_trigger(SAVED, False, 3, 100_000, 50_000, 0, n=270) == 1
    assert units_trigger(SAVED, True, 10, 100_000, 50_000, 0) == 0   # (a feed without n4: nothing bought)
    assert abs(sale_hours("scroll", 1) - 26.33) < 1e-9 and sale_hours("equip", 100) < sale_hours("equip", 1)
    print("buy_rule self-check ok:", rule_describe())
