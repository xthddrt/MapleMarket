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


LIST_AT = 1.0     # our store lists at this x fair, rounded down (store.sell_price; owner, 2026-12-07: "i want to set no
                  # discount so sell is just based on fair rounded down", then "lets implement rule C"; OWNER_DECISIONS
                  # 95; the S-curve cap, 0.80 x our list price, is 0.80 x fair with it). Was 0.975 from 2026-12-03 ("lets set sell price
                  # to be .975 x fair rounded down", after the 1-2 h price forecast came out too weak to price by,
                  # research/trend_sell/README.md: the market cooled at noon on 2026-12-01, a listing selling ~2.5x slower,
                  # and 1% of price is 13-15% of speed), 0.98 for a few hours that day ("make selling to be .98*fair"),
                  # 0.99 from 2026-12-01 ("it is now 1% discount rounded down 3 digits + 999s"), 0.98 from 2026-11-25
                  # ("lets do 2% under fair and lets do rounded down to 9s with 3 leading digits").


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
    LIST_AT x fair, rounded down), after the fee: the expected profit logged with a buy and sent with an order (owner,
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
USE_S_CURVE = True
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
S_CAP_OF_LIST = 0.80   # the cap is this x our list price (owner, 2026-12-04: "can you see the S curve 0.8 limit is based on
                       # fair or our listed price which is .975*fair? i want to make it .8*.975*fair"; OWNER_DECISIONS 82)
S_CEILING = round(S_CAP_OF_LIST * LIST_AT, 4)   # the cap: never a bid over this x fair, every kind (0.80 since the list
                                                # price is fair, 2026-12-07; 0.78 at LIST_AT 0.975 from 2026-12-04; 0.80
                                                # x fair from 2026-10-14 to 2026-12-04)
# (Refit 2026-12-04 on all the data, 11-10 to 12-03, under the 0.78 cap, the same recipe (the mesos-weighted 2% pinball
#  loss of min(S, cap), floor, top, half-way and steepness fitted, kept to a real S: floor 0..cap, top under 1.2,
#  steepness 0.3..8); owner: "the 0.78 cap with the all-data refit is what looks like it makes the most sense"; OWNER_DECISIONS
#  83; research/scurve_refit/refit14.py, plot.py). Stackable bids 0.60 / 0.73 / 0.78 x fair at 10k / 100k / 1M (were
#  0.53 / 0.80 / 0.80, buying 2.7% of the mesos against the 2% aimed at); NX 0.74 to ~700k, then 0.78; Etc 0.72 to ~60k,
#  then 0.78. Were, from 2026-11-27: stackable (0.28, 10,900, 1.62) top 0.81, not stackable (0.74, 587,300, 2.44) top
#  0.88; Etc from 2026-11-30 (0.6812, 28,698, 2.992) top 0.8061.)
# (Refit 2026-12-08 on the NEW fair (fair_formula, live 2026-12-08), every kind at the cheapest 3.5% of mesos under the
#  0.80 cap, all the data 11-10 to 12-07, traded items only, each lot against the fair the PCs held at its hour (owner:
#  "refit the buy curves on the new fair", then "Build 3.5%" after the all-data replay; OWNER_DECISIONS 100;
#  research/scurve_refit/2026-12-08). Replay of 24.3 days, all four kinds: 2,792 buys, +217.6M at our list, 111 losing
#  (1.6M lost), 22 never resold (equipment, 0.8M paid); the old curves on the new fair 1,888, +201.7M, 54, 24. Stackable
#  bids 0.66 / 0.80 / 0.80 x fair at 10k / 40k / 100k+; NX 0.79 to about 200k, the cap from 220k; Etc the cap from 2,600.
#  Were, from 2026-12-04 (the old fair's all-data 2% refit, below): stackable (0.0, 1,453, 0.5485) top 0.802, not
#  stackable (0.7352, 766,961, 8.0) top 1.2; Etc from 2026-12-05 (0.226, 2,384, 1.219) top 1.2.)
S_CURVE = {True: (0.4656, 14_423, 1.1202),   # stackable: floor, half-way fair, steepness (the 3.5% refit of 2026-12-08)
           False: (0.7869, 337_403, 8.0)}    # not stackable
S_TOP = {True: 0.9472, False: 1.2}           # each S's own top (its upper bound before the cap)
# THE ETC S-CURVE (owner, 2026-11-30: "The S-curve parameters to use is the one we just fitted for ETC items 2% one"): the
# owner's Etc items (trade_items.is_etc) are bought at or under min(S_CEILING, this S) x fair, a stackable's minimum fair
# as any other's. The same fit as the live curves (scurve_cap_fit.py: the mesos-weighted 2% pinball loss of min(S, 0.80),
# floor, top, half-way and steepness all fitted) on every sale and the cheapest quarter of each item's offers under fair
# of the 122 stackable Etc items with 10+ sales, 2026-11-11 to 11-30 (299,847 sales, 44,139 offers, against the Fair
# tab's fair just before each; lots under 10% of fair left out as errors: Mushroom Spore's fair read Mushmom Spore's).
# 68% of fair on cheap items, 74% at 29,000, 80% (the cap) from about 100,000.
# (Refit 2026-12-05 on the twelve items of the owner's Etc list (the seven of 11-30 and Black Crystal Ore, Piece of Ice,
#  Arwen's Glass Shoe, Black Sack: Mano and Stumpy), every sale 11-11 to 12-05 and this PC's offers, 33,562 lots, by the
#  same recipe under the 0.78 cap (research/scurve_refit/etc_refit12.py); owner: "this is fine implement this new S curve
#  for ETC. and update the tabs on the website as well as our buy rules with it"; OWNER_DECISIONS 94. The bid is the cap,
#  0.78 x fair, from about 3,000 (every item on the list); was 0.72 under ~50,000, then 0.78: 1.75% of the lots' mesos
#  bought, 1.94% now (target 2%). Was, from 2026-12-04: (0.7156, 69,004, 8.0) top 1.2, the all-data refit on the seven.)
S_CURVE_ETC = (0.1478, 2_461, 8.0)         # floor, half-way fair, steepness (the 3.5% refit of 2026-12-08 on the new fair,
#                                            above S_CURVE; was (0.226, 2,384, 1.219), the 2026-12-05 refit on the twelve)
S_TOP_ETC = 1.2


# A STACKABLE'S MINIMUM FAIR (owner, 2026-11-26: "for stackables the minimum is 10k. and nonstackables is 40k which is what
# it already is"; OWNER_DECISIONS 57): a stackable under this fair is never a buy, whatever its price. Under 10k the rule
# made about 19 shop visits a day for 74k at our list, single units all, each visit closing our store for 1.7 minutes
# (research/optimize/stackable_floor/README.md). A piece's minimum is the buyer's (buyer.PIECE_MIN_FAIR, 40,000).
STACK_MIN_FAIR = 10_000
PIECE_MIN_FAIR = 40_000   # an NX piece's or a star set's least fair worth a trip (owner, 2026-11-26; 11-29: "nx 40k or
                          # higher"): the buyer's and the Deviation tab's one number (equipment's own: equip_feed.MIN_FAIR)
# AN OFFER'S MINIMUM PROFIT, EVERY KIND (owner, 2026-12-03: "i feel like we buy too many scrolls ... instead of say 10k
# fair value scroll min, make it so its like 10k profit minimum or even 15k profit"; then "no i want it for all items
# effectively 15k profit min. so including nx, equip, etc, use everything"; OWNER_DECISIONS 81): an offer is a buy only
# when the units we'd buy bring this much or more at our list (list_profit: the store's price, the fee taken): a stat
# scroll's or an Etc item's whole offer, an NX piece, a star set, an equipment copy (its table's sell price as the fair),
# on top of each kind's least fair above (an NPC lot has its own: buyer.NPC_MIN_PROFIT, 10,000 too). 10,000 since 2026-12-07
# (owner: "lets implement rule C. list at fair rounded to 3 digit then 9s and 10k min-profit"; OWNER_DECISIONS 95): in a
# replay of 23 days (research/scurve_refit/2026-12-07) it added ~190 trips (+18%) for +2.5M over 15,000 at the list
# price at fair, no more losers. 15,000 from 2026-12-03: the buy orders of 2026-11-27 to 12-04, both accounts (954
# orders, 806 trips, 116 a day): 253 orders were under 15,000 (scrolls 215, Etc 19, NX 12, equipment 4, NPC 3); without
# them 29 fewer trips a day (25%) for 281k a day, 3.0% of all the expected profit. Scroll lots under it also sold slowest
# (1-2k realized per slot-hour against 12-86k for 20k+ lots).
MIN_PROFIT = 10_000


def lot_pays(stackable, fair, price, units=1, item_id=None):
    """True when an offer is worth its trip: the units we'd buy (a stackable's whole offer, a piece's one) bring MIN_PROFIT
    or more at our list (list_profit), any kind. item_id: kept for the callers (no kind is left out)."""
    return list_profit(fair, price, max(int(units or 1), 1) if stackable else 1) >= MIN_PROFIT


def s_curve(stackable, item_id=None):
    """(floor, top, half-way fair, steepness) of the S-curve an item is bought on: the Etc curve for the owner's Etc items
    (trade_items.is_etc), else the kind's (stackable or not)."""
    import trade_items
    if trade_items.is_etc(item_id):
        lo, mid, g = S_CURVE_ETC
        return lo, S_TOP_ETC, mid, g
    lo, mid, g = S_CURVE[bool(stackable)]
    return lo, S_TOP[bool(stackable)], mid, g


def s_share(stackable, fair, item_id=None):
    """The S-curve's bid / fair at this fair (0 with no fair): the kind's S (the Etc curve for an item of
    trade_items.is_etc), never over S_CEILING."""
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


def min_fair_ok(stackable, fair, item_id=None):
    """True when the item's fair is enough to buy at all: a piece always (its own minimum is the buyer's, PIECE_MIN_FAIR),
    a stackable at STACK_MIN_FAIR or more, an item of trade_items.ANY_FAIR at any fair (owner, 2026-12-05: Black Crystal
    Ore, fair ~3,300, "make sure its integrated properly"; the profit an offer must bring, MIN_PROFIT, decides)."""
    import trade_items
    try:
        any_fair = item_id is not None and int(item_id) in trade_items.ANY_FAIR
    except (TypeError, ValueError):
        any_fair = False
    return not stackable or (fair or 0) >= STACK_MIN_FAIR or any_fair


def is_buy(mf, stackable, fair, price, M, sigma=None, name=None, item_id=None):
    """True if one unit at this price is a buy: at or under the S-curve's bid (item_id: the Etc curve for an item of
    trade_items.is_etc), a stackable only at a fair of STACK_MIN_FAIR or more (USE_S_CURVE). Without it: the factors when
    the feed has them, else the margin trigger above; or, with the item's sigma_log10, SIGMA_BUY standard deviations or
    more below fair; or at or under RATIO_BUY x fair. name: the item's game name (a Lesser scroll's slot charge)."""
    if USE_S_CURVE:
        return bool(fair and fair > 0 and price and price > 0 and price <= s_share(stackable, fair, item_id) * fair
                    and min_fair_ok(stackable, fair, item_id))
    if sigma_buy(fair, price, sigma) or ratio_buy(fair, price):
        return True
    if USE_FACTORS and (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return b is not None and price > 0 and price <= b * fair
    if not fair or fair <= 0 or price <= 0 or price > CAP * fair:
        return False
    return margin(mf, fair, price) >= slot_charge(stackable, M, fair, name) + k_of(M) * price


def limit_price(mf, stackable, fair, M, name=None, item_id=None):
    """The highest price per unit the trigger buys at (0: never a buy): the S-curve's bid (item_id: the Etc curve for an
    item of trade_items.is_etc), 0 for a stackable under STACK_MIN_FAIR (USE_S_CURVE); else with the
    factors (USE_FACTORS), b(fair) x fair (0: below the model's range), else the margin rule's limit."""
    if USE_S_CURVE:
        return (s_share(stackable, fair, item_id) * fair if fair and fair > 0 and min_fair_ok(stackable, fair, item_id)
                else 0.0)
    if USE_FACTORS and (mf or {}).get("factors"):
        b = factor(mf["factors"], "scroll" if stackable else "nx", fair, "b")
        return 0.0 if b is None else b * fair
    a = slot_charge(stackable, M, fair, name)
    return max(0.0, min(CAP * fair, ((1 - mf["fee"]) * store_price(fair, mf["loc"]) - a) / (1 + k_of(M))))


def units_trigger(mf, stackable, qty, fair, price, M, sigma=None, name=None, item_id=None):
    """THE BUY DECISION (every PC, the money account and the ones sending orders alike): the units of an offer to buy.
    An NX piece: 1 if it's a buy. A stat scroll or an Etc item: the WHOLE offer if one unit is a buy (owner, 2026-10-12:
    "there should be no limit"; only our mesos limit it, buyer.on_page), and only when those units bring MIN_PROFIT or
    more at our list (lot_pays, every kind). item_id: an Etc item's own curve (s_curve)."""
    if not is_buy(mf, stackable, fair, price, M, sigma, name, item_id):
        return 0
    if not lot_pays(stackable, fair, price, qty, item_id):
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
            f"steepness {S_CURVE_ETC[2]:g}; every offer only when it brings {MIN_PROFIT:,}+ at our list")
