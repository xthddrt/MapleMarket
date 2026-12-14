"""THE BUY TRIGGER (owner, 2026-11-19: "adjust the live buyers logic to this S curve trigger exactly"; OWNER_DECISIONS
56): which offers of the traded items (stat scrolls and other stackables, NX pieces, stars, the owner's Etc items) to buy,
every PC alike. A unit is a buy at or under min(S_CEILING, S(fair)) x fair, S the kind's S-curve:

    S(fair) = floor + (top - floor) / (1 + (half_way / fair) ^ steepness)

a stackable only at STACK_MIN_FAIR or more (an item of trade_items.ANY_FAIR at any fair), a piece at PIECE_MIN_FAIR or
more (the buyer's check), an item only once MIN_SALES of its sales are known, and an offer only when one unit brings its
kind's min_profit at our list (list_profit; NX 25,000, equipment and stars 100,000, the rest 50,000). Equipment: its own
base (equip_feed.py) under its own cap (0.75 since 2026-12-13) and MIN_PROFIT_TOP. The rules before it (the margin rule's slot charges, K_REF and 0.80 CAP; the sigma and ratio triggers; the
LP's factors) were switched off 2026-11-19 and removed 2026-12-08 (owner: "remove all the dead code"): git history and
research/optimize/mesos_filter.py have them.
"""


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
    store.sell_price lists at it, list_profit counts it."""
    p = int(fair * loc)
    step = 10 ** max(len(str(p)) - 3, 0)
    if step == 1:
        return max(1, p)
    return (p + 1) // step * step - 1          # (the nearest such price at or under p)



def list_profit(fair, price, units=1):
    """What units bought at price each bring when our store sells them at its real list price (store_price at LIST_AT:
    LIST_AT x fair, rounded down), after the fee: the expected profit logged with a buy and sent with an order (owner,
    2026-11-28: "Only fix the profit"; it was counted at fair, ~4% high). The bids stay on fair."""
    return units * ((1 - SAVED["fee"]) * store_price(fair, LIST_AT) - price)


# THE SAVED BUY PARAMETERS (owner, 2026-10-17: "we will save one and update at my manual request"): the market's fee on a
# sale and our list factor, passed along by the buyer (buyer.rule_params); trading_mesos: logs only. An item is bought
# only once MIN_SALES of its sales are known (its fair needs them). Change these only at the owner's request.
SAVED = {"rule": "mesos", "fee": 0.03, "loc": 1.0, "trading_mesos": 4_000_000}
MIN_SALES = 5   # (owner, 2026-12-13: "sales history reduce it to 5 known sale of the item"; OWNER_DECISIONS 201; 10 before)


# THE S-CURVE TRIGGER, THE LIVE BUY RULE (owner, 2026-11-19: "now i want you to adjust the live buyers logic to this S curve
# trigger exactly"; OWNER_DECISIONS 56): a unit is a buy when its price is at or under fair x share(fair),
#     share = floor + (S_CEILING - floor) / (1 + (half_way / fair) ^ steepness)
# with S_CEILING for both kinds and (floor, half-way fair, steepness) per kind: a stackable (a stat scroll unit) or not
# (an NX piece; stars / bullets, one set a slot). The Deviation tab's rule, the same numbers: the fit of 2026-11-19
# (research/optimize/fit_bid_scurve.py; research/optimize/DEVIATION_SCURVE.md). The tab's Refit changes the website's
# numbers only; these change at the owner's request ("we will save one and update at my manual request", 2026-10-17).
# The item checks: the buy list, MIN_SALES known sales, NX tradable after a transaction, our mesos.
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
STACK_MIN_FAIR = 0   # NO FLOOR since 2026-12-13 (owner: "lets remove minimum fair floors rule"; OWNER_DECISIONS 201): the minimum
                     # profit a unit decides alone (10,000 from 2026-11-26, decision 57)
PIECE_MIN_FAIR = 0   # no floor since 2026-12-13 (OWNER_DECISIONS 201); was 40,000: an NX piece's or a star set's least fair worth a trip (owner, 2026-11-26; 11-29: "nx 40k or
                          # higher"): the buyer's and the Deviation tab's one number (equipment's own: equip_feed.MIN_FAIR)
# AN OFFER'S MINIMUM PROFIT, EVERY KIND (owner, 2026-12-03: "i feel like we buy too many scrolls ... instead of say 10k
# fair value scroll min, make it so its like 10k profit minimum or even 15k profit"; then "no i want it for all items
# effectively 15k profit min. so including nx, equip, etc, use everything"; OWNER_DECISIONS 81): an offer is a buy only
# when the units we'd buy bring this much or more at our list (list_profit: the store's price, the fee taken): a stat
# scroll's or an Etc item's whole offer, an NX piece, a star set, an equipment copy (its table's sell price as the fair),
# on top of each kind's least fair above (an NPC lot has its own: buyer.NPC_MIN_PROFIT, 15,000 too). 15,000 since 2026-12-10
# (owner: "im going to increase minimum profit needed from 10k to 15k for all buy order across everything"; OWNER_DECISIONS
# 161). 10,000 from 2026-12-07
# (owner: "lets implement rule C. list at fair rounded to 3 digit then 9s and 10k min-profit"; OWNER_DECISIONS 95): in a
# replay of 23 days (research/scurve_refit/2026-12-07) it added ~190 trips (+18%) for +2.5M over 15,000 at the list
# price at fair, no more losers. 15,000 from 2026-12-03: the buy orders of 2026-11-27 to 12-04, both accounts (954
# orders, 806 trips, 116 a day): 253 orders were under 15,000 (scrolls 215, Etc 19, NX 12, equipment 4, NPC 3); without
# them 29 fewer trips a day (25%) for 281k a day, 3.0% of all the expected profit. Scroll lots under it also sold slowest
# (1-2k realized per slot-hour against 12-86k for 20k+ lots).
# PER UNIT, BY KIND (owner, 2026-12-10 ~17:00 CST: "I want to set minimum profit needed per trip (by trip i mean per unit,
# so for stackable 1 unit is 1) and it is set at 25k for NX, 50k for Scrolls and ETC and all others, 100k+ for Equipments
# and Stars"; asked whether a lot of 3 bringing 20,000 each is skipped: "Per Unit"; "Yes fully replace the 50k rule thats we
# set today"; OWNER_DECISIONS 163, replacing 162's temporary 50,000 / NX 15,000): ONE unit bought at the price must bring
# this much at our list (list_profit of 1), whatever the offer's size: MIN_PROFIT_NX an NX item (is_nx: a cash item, not
# a star set), MIN_PROFIT_TOP an equipment copy or a star set, MIN_PROFIT a stat scroll, an Etc or Use item, a bullet set.
# An NPC lot has its own, a whole lot's (buyer.NPC_MIN_PROFIT, 15,000 since 2026-12-12). 20,000 / 40,000 / 80,000 since 2026-12-10 ~18:00
# CST (owner: "lets reduce it to 20k 40k 80k for the minimum profit instead of 25, 50, 100"; OWNER_DECISIONS 168): the
# half-minimums a shop's offers count at (SHOP_SHARE) 10,000 / 20,000 / 40,000 with them. 15,000 / 30,000 / 60,000 since
# 2026-12-12 (owner: "lets reduce minimum profit to 15k for NX, 30k for everything else and 60k for equipments now";
# OWNER_DECISIONS 199; star sets stay with equipment): the shop's half-minimums 7,500 / 15,000 / 30,000.
# 10,000 / 20,000 / 40,000 since 2026-12-13 (owner: "lets reduce profit per unit to 10k, 20k, 40k nx, scrolls/etc/others,
# equips"; OWNER_DECISIONS 201; star sets stay with equipment). MIN_PROFIT_TOP 80,000 since 2026-12-14 (owner: "lets bring
# equipments back up to 3 identical sales minimum and have it raised to 80k min profit"; OWNER_DECISIONS 208; star sets
# stay with equipment): the 40-80k copies were 75 of 434 equipment buys in 12-07..12-14, 2.5M realized, the least
# per store hour of any kind but Etc (10.6k), while the NX waited for the store's slots.
MIN_PROFIT = 20_000
MIN_PROFIT_NX = 10_000
MIN_PROFIT_TOP = 80_000
# A SHOP WORTH THE TRIP (owner, 2026-12-10 ~17:30 CST: "if the entire store's combine potential trades expected profit is
# >=100k, then you buy it as well ... profit needed to be considered is half of what usually you need for 1 trip per unit.
# so say there is 10 nx items that have expected profit of 13k, then that is 130k of edge in a shop you go. or if its
# stackable and each per unit is 25k or higher and theres 5 then there is 125k then you go ... so its also per shop";
# "npc lots separate"; "if some are gone you still buy what you agreed to go buy. an in order from most expected
# profit"; OWNER_DECISIONS 165): in one shop, every offer under its bid whose one unit brings SHOP_SHARE of its kind's
# min_profit or more counts with all its units' expected profit (list_profit), the ones over the full minimum too; when
# they come to SHOP_MIN or more, every one of them is bought (buyer.on_page sends the half-minimum ones as orders of
# purpose "shop", and the buyer takes such an order at SHOP_SHARE: buyer.order_units). NPC lots are not counted.
# 50,000 since 2026-12-12 (owner, 2026-12-12: "you can also reduce npc lot min to 15k as well and shop total you can make it 50k min"; OWNER_DECISIONS 200); 100,000 before.
# REMOVED 2026-12-13 (owner: "lets remove the shop total buy trigger rule"; OWNER_DECISIONS 201): SHOP_SHARE 1.0, so every offer needs
# its kind's whole minimum a unit on its own and none is held for its shop's total (buyer.on_page's "half" never true;
# SHOP_MIN then unused). Was 0.5 of the minimum, the shop's together SHOP_MIN or more.
SHOP_MIN = 50_000
SHOP_SHARE = 1.0


def min_profit(nx=False, item_id=None, equip=False, share=1.0):
    """The profit one unit must bring at our list: MIN_PROFIT_NX for an NX piece (nx: is_nx of its feed row),
    MIN_PROFIT_TOP for an equipment copy (equip) or a star set (its item id), MIN_PROFIT for every other kind; times share
    (SHOP_SHARE: an offer counted toward a shop's SHOP_MIN)."""
    if nx:
        return share * MIN_PROFIT_NX
    import trade_items
    try:
        star = item_id is not None and int(item_id) // 10000 == trade_items.RECHARGE[0]
    except (TypeError, ValueError):
        star = False
    return share * (MIN_PROFIT_TOP if equip or star else MIN_PROFIT)


def lot_pays(stackable, fair, price, units=1, item_id=None, nx=False, equip=False, share=1.0):
    """True when an offer is worth its trip: one unit bought at price brings min_profit(nx, item_id, equip, share) or more
    at our list (list_profit of 1; owner, 2026-12-10: per unit, a stackable's lot no bigger for its size). share:
    SHOP_SHARE for an offer of a shop worth the trip. stackable, units: kept for the callers."""
    return list_profit(fair, price, 1) >= min_profit(nx, item_id, equip, share)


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


# A NEW ITEM'S FAIR, CUT FOR THE TRIGGER (owner, 2026-11-25, NX: "new nx items tend to have fair prices that start high
# right when everyone wants them and drift lower within 12 hours to 24 hours drastically"; 2026-12-09, every kind: "can you
# refit to real data better, it doesnt have to end in just 3 days the cuts ... 5days if needed", "i like the fit except for
# equipments it should be jumpy", "ok lets implement median fits for all items"; then "no i want a nice fit for all, for
# equipments too so it can increment by the hour"): the trigger decides an item first sold h hours ago by
# fair x (1 - cut(h)), the cut its group's, fitted to the median item's fair a day later against the fair at each sale
# (research/new_item_cuts: the launches of 11-18, 11-25 and 12-02, items never listed before; NX 150 crate pieces,
# equipment 46, scrolls 19, Use 5, Etc 11). A fast part and a slow part, worked out at each check (no steps):
#     cut(h) = a x 0.5 ^ (h / h1) + b x 0.5 ^ (h / h2) x (1 - (h / 120) ^ k)
# (h2 None: the slow part doesn't halve; k None: no easing, NX's and Use's last 0.1% ends at 5 days). Equipment's slow
# part holds near 11% (its median drop from 12 h to 4 days) and eases to 0 by 5 days; scrolls' and Etc's ease out too.
# Every cut ends 5 days (NEW_CUT_END_H) after the first sale. The trigger only: what we list at and the logs' fair are
# the feed's. Stars, bullets, pets, Setup: none.
NEW_CUTS = {             # group: (a, h1, b, h2, k)              takes off at 0 / 6 / 12 / 24 / 48 / 96 h
    "NX": (0.20, 2, 0.16, 16, None),          # 36 / 15 / 10 /  6 /  2 / 0%
    "Scroll": (0.56, 3, 0.13, None, 2),       # 69 / 27 / 16 / 13 / 11 / 5%
    "Use": (0.03, 12, 0.22, 16, None),        # 25 / 19 / 15 /  9 /  3 / 0%
    "Etc": (0.17, 5, 0.10, 120, 2),           # 27 / 17 / 12 /  9 /  6 / 2%
    "Equipment": (0.51, 1.75, 0.11, None, 8),  # 62 / 16 / 11 / 11 / 11 / 9%
}
NEW_CUT_END_H = 120.0  # no cut from 5 days after the item's first sale
NEW_NX_DATA_DAYS = 3   # an item first seen in our data's first days was traded all along (we had no data yet): not new


def first_seen_new(first_seen_ms, data_first_ms):
    """When a new item was first seen (ms), or None for one that isn't new as far as our data tells: first seen in
    the data's first NEW_NX_DATA_DAYS days (the pricing feed's first_seen_ms, the Deviation tab's cut)."""
    if not first_seen_ms or data_first_ms is None or first_seen_ms <= data_first_ms + NEW_NX_DATA_DAYS * 86_400_000:
        return None
    return first_seen_ms


def new_share(group, first_seen_ms, at_ms):
    """The share of a new item's fair the trigger decides by at at_ms: 1.0 for an item that isn't new, from 5 days
    after its first sale, or of a group with no cut (group: NEW_CUTS's)."""
    if not first_seen_ms or group not in NEW_CUTS:
        return 1.0
    h = max(0.0, (at_ms - first_seen_ms) / 3_600_000)
    if h >= NEW_CUT_END_H:
        return 1.0
    a, h1, b, h2, k = NEW_CUTS[group]
    slow = b * (0.5 ** (h / h2) if h2 else 1.0) * (1 - (h / NEW_CUT_END_H) ** k if k else 1.0)
    return 1 - a * 0.5 ** (h / h1) - slow


def new_nx_share(first_seen_ms, at_ms):
    """The share of a new NX item's fair (the Deviation tab's)."""
    return new_share("NX", first_seen_ms, at_ms)


def cut_group(row):
    """The new-item cut a feed row takes: NX for an NX piece of group NX (stars and bullets are an "NX piece" too, sold
    one a set: not NX; a feed without groups: NX), a Scroll, Use or Etc stackable its group's; None: no cut."""
    kind, group = row.get("kind"), row.get("group", "NX")
    if kind == "NX piece":
        return "NX" if group == "NX" else None
    return group if kind == "stackable" and group in ("Scroll", "Use", "Etc") else None


# Traded enough to buy (owner, 2026-12-10: "for all items we don't trade it if sales N * fair <= 1mil", "the filter is
# for all non-nx items. nx items doesnt have a 1M filter"): the item's sales N (4-day half-life, as of now) x its fair
# over TRADED_MIN; equipment by its copy's (equip_feed.decide). Backtest (all_7d.db, 12-05..12-09, on the credible-low fair
# with the price-down over our limit): 72 of 1,343 buys cut (42 equipment, 26 NX, 4 scrolls; 2.75M spent, +0.97M on
# what sold, 1.70M unsold), +0.7M revenue less spent, 47 fewer lots unsold.
# OFF since 2026-12-10 ~11:40 CST (owner: "lets remove the 1 mil N * Fair filter. for all items"): in its first day
# it would have cut 31 equipment buys, 5 already sold for +662k (Emerald Earrings 70k -> 398,999), none under what we
# paid. A better fair-and-N filter is being worked out. TRADED_MIN 0: off; a number turns it back on.
TRADED_MIN = 0


def traded_enough(n, fair):
    """True when sales N x fair is over TRADED_MIN (the filter off, TRADED_MIN 0, or an N or fair not known: True)."""
    return not TRADED_MIN or n is None or not fair or n * fair > TRADED_MIN


def is_nx(row):
    """An NX item (fair_formula.kind's NX, by its feed row): an NX piece of group NX (a feed without groups: NX) or Pet, or
    an NX stackable (group NX: Megaphones, Mystery Fashion Crates, slot films). Star and bullet sets, NX pieces of another
    group, are not. Its fair the blend with no credible low and its minimum profit MIN_PROFIT_NX (owner, 2026-12-10)."""
    kind, group = row.get("kind"), row.get("group", "NX")
    return (kind == "NX piece" and group in ("NX", "Pet")) or (kind == "stackable" and row.get("group") == "NX")


def trigger_fair(row, now_ms=None):
    """The fair the trigger decides a feed row by: the row's, cut for a new item (the feed's first_seen_ms, the item's
    first sale; none: an item we have known all along, or a feed made before 2026-11-25); 0 for an item other than NX
    whose sales N x fair is TRADED_MIN or less (traded_enough: never a buy). Equipment's: buyer.on_page."""
    import time
    if row.get("fair") and not is_nx(row) and not traded_enough(row.get("s_n"), row["fair"]):
        return 0.0
    g = cut_group(row)
    if g is None or not row.get("fair"):
        return row.get("fair")
    return row["fair"] * new_share(g, row.get("first_seen_ms"), now_ms or time.time() * 1000)


def bid_fair(row, now_ms=None):
    """The fair the bid is on: the formula's ("fair_formula": the feed's fair before the credible low; owner, 2026-12-10,
    OWNER_DECISIONS 179: "split them out so its lower of those scenarios not combined"), with trigger_fair's new-item
    cut and 0 as trigger_fair's. The row's "fair" (the lower of the formula's and the credible low) stays the list fair
    the profit is counted at; the credible low itself is a cap of its own (units_trigger's cap), and the line the
    server's (low_offers). A row without "fair_formula" (NX, an equipment row, an older feed): trigger_fair's."""
    f = trigger_fair(row, now_ms)
    if not f or not row.get("fair") or not row.get("fair_formula") or row["fair_formula"] <= row["fair"]:
        return f
    return f * row["fair_formula"] / row["fair"]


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
    trade_items.is_etc), a stackable only at a fair of STACK_MIN_FAIR or more. mf, M, sigma, name: kept for the callers."""
    return bool(fair and fair > 0 and price and price > 0 and price <= s_share(stackable, fair, item_id) * fair
                and min_fair_ok(stackable, fair, item_id))


def limit_price(mf, stackable, fair, M, name=None, item_id=None, cap=None):
    """The highest price per unit the trigger buys at (0: never a buy): the S-curve's bid on fair (item_id: the Etc curve
    for an item of trade_items.is_etc; bid_fair's for a feed row), 0 for a stackable under STACK_MIN_FAIR, never over
    cap (the credible low, units_trigger's). mf, M, name: kept for the callers."""
    lim = s_share(stackable, fair, item_id) * fair if fair and fair > 0 and min_fair_ok(stackable, fair, item_id) else 0.0
    return min(lim, cap) if cap else lim


def units_trigger(mf, stackable, qty, fair, price, M, sigma=None, name=None, item_id=None, nx=False, share=1.0,
                  bid_on=None, cap=None):
    """THE BUY DECISION (every PC, the money account and the ones sending orders alike): the units of an offer to buy.
    An NX piece: 1 if it's a buy. A stat scroll or an Etc item: the WHOLE offer if one unit is a buy (owner, 2026-10-12:
    "there should be no limit"; only our mesos limit it, buyer.on_page), and only when one unit brings its kind's
    min_profit at our list (lot_pays: per unit; nx: an NX piece's MIN_PROFIT_NX, a star set MIN_PROFIT_TOP by its
    item_id). item_id: an Etc item's own curve (s_curve). share: SHOP_SHARE for an offer of a shop worth the trip.
    The price is the lowest of three apart (owner, 2026-12-10, OWNER_DECISIONS 179): the S-curve's bid on bid_on (the
    formula's fair, bid_fair; None: fair), cap (the credible low; None: none) and the server's 12.5% line; fair is the
    list fair the profit is counted at."""
    if (cap and price > cap) or not min_fair_ok(stackable, fair, item_id) or \
            not is_buy(mf, stackable, fair if bid_on is None else bid_on, price, M, sigma, name, item_id):
        return 0
    if not lot_pays(stackable, fair, price, qty, item_id, nx=nx, share=share):
        return 0
    return int(qty) if stackable else 1


def s_describe():
    """The S-curve trigger in one line (logs, the Deviation tab's 'Live buyer's rule')."""
    (sl, sm, sg), (nl, nm, ng) = S_CURVE[True], S_CURVE[False]
    return (f"S-curve: bid / fair = the lower of {S_CEILING:g} and floor + (top - floor) / (1 + (half-way / fair)^steepness); "
            f"stackable floor {sl:g}, top {S_TOP[True]:g}, half-way {sm:,.0f}, steepness {sg:g}, only at fair {STACK_MIN_FAIR:,}+; "
            f"non-stackable floor {nl:g}, top {S_TOP[False]:g}, half-way {nm:,.0f}, steepness {ng:g}; "
            f"the owner's Etc items floor {S_CURVE_ETC[0]:g}, top {S_TOP_ETC:g}, half-way {S_CURVE_ETC[1]:,.0f}, "
            f"steepness {S_CURVE_ETC[2]:g}; every offer only when one unit brings {MIN_PROFIT:,}+ at our list "
            f"(an NX piece {MIN_PROFIT_NX:,}+, an equipment copy or a star set {MIN_PROFIT_TOP:,}+), or {SHOP_SHARE:g} of "
            f"that when a shop's such offers bring {SHOP_MIN:,}+ together")
