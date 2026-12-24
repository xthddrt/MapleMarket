"""THE PRICES. Every item goes through the same five steps; a kind differs only in its numbers, and every such number is
in one table, KINDS (owner, 2026-12-14: "i want to try to simplify the logic as there are alot of moving parts and each
category is slightly different ... consolidation that makes sense and logically is correct while maintaining maximum
simplicity"; OWNER_DECISIONS 219; research/pricing_review).

  1. fair         fair()        the lower of the sales median and the quote median over the kind's premium, every kind
                                (NX too since 2026-12-15, the blend before: OWNER_DECISIONS 250; fair_formula.py holds
                                the medians, the two formulas and the premiums). The blend of the two is THE fair (the Fair tab's, the most accurate: OWNER_DECISIONS 215) and what our
                                store lists at (below); what we buy on goes by the lower (owner, 2026-12-14: "i still
                                want to have the logic of the buy price being based on the lower of sales, quotes
                                median/premium, credible low and the 60min low")
  2. list fair    list_fair()   the credible low when it is under fair; the blend when the credible low and the cheapest
                                other offer are both over fair; else fair. NX: fair as it is
  3. list price   cut()         the list fair, or 2.5% to 5% under it when another seller offered it for less in the
                                last OFFERS_MIN minutes (NX never). Steps 2 and 3 are the careful resale price a BUY is
                                judged on ("our list price" in a bid's words); the store listed at it until
                                OWNER_DECISIONS 227 and no longer does
  4. bid          bid()         the most we pay for one unit: the lower of cap x the list price x the chance it sells
                                (chance(): its sales in mesos, N x its fair, against CHANCE_BAR; an item's N the
                                Fair table's, row_chance; an equipment copy's its identical copies', equip_feed.price)
                                and what leaves the kind's minimum profit after the fee; a new
                                item's list price cut first (new_share). On the list price, never over fair: step 2's
                                blend raises what we list at, never what we pay (bid_on)
  5. buy line     over_line()   never over BUY_LINE x the lowest other offer of the last OFFERS_MIN minutes

OUR STORE'S PRICE is one rule for every kind, and nothing else moves it (owner, 2026-12-15: "have it fully replace all
other listing price logic in terms of price adjustments. you just list at blended fair. and then use this to cut every
30min"; OWNER_DECISIONS 227): store_fair(), the blend, for something's first CUT_EVERY_MIN minutes in our store; then a cut
of list_cut() of its price at the first set-up after each further CUT_EVERY_MIN minutes there (cuts_due(): one cut a
set-up, our store relisted by itself after CUT_EVERY_MIN minutes up: store_policy.timed_relist), with no end to it (owner,
2026-12-15: "there should be no 70% floor. you should just keep cutting"; OWNER_DECISIONS 233) but an NX piece's palette
floor: list_price(), rounded down by store_price(). No other seller's offer is in it.

"Another seller's offer" is one we would not buy ourselves: an offer at or under bargain(), cap x our list price (x the
chance it sells), is a bargain, no price to go by (the credible low, the cheapest other offer; the buy line counts every
offer). The server's feed does steps 1 and 2 for items (research/lean, central_server.feed_cl); equip_feed.price
does them for an equipment copy (same item, stats and slots left); the scraper, the server's order check and the buyer
all ask step 4 here, and store.plan asks the store's price. The owner's numbers change only at the owner's word.

Standard library only: no game, no network.

    python pricing.py      its self-check
"""
import math

import fair_formula as F

FEE = 0.03            # the market's fee on a sale
OFFERS_MIN = 60       # every rule that reads other sellers' offers reads the last 60 minutes (owner, 2026-12-14: "One
#                       window for the offer rules looks good, lets do 60min for everything"; the list cut read 30 until
#                       then); an equipment copy's credible low alone reads longer (its KINDS row: identical copies are rare)
CL_BAND = 0.15        # the credible low: the cheapest other offer with another within 15% over it (OWNER_DECISIONS 164)
LIST_UNDER, LIST_MOST_UNDER = 0.975, 0.95   # step 3: 2.5% under an offer below the list fair, never more than 5%
#                                             (owner, 2026-12-09 and 12-10; OWNER_DECISIONS 118, 135)
# The store's price (OWNER_DECISIONS 227): a cut of CUT_MOST x CUT_FAIR / (blend + CUT_FAIR) every CUT_EVERY_MIN minutes in
# our store: 8.3% at 100,000, 5% at 500,000, 3.3% at 1,000,000, 0.9% at 5,000,000. A cheap item holds a slot another sale
# could have, a dear one is worth the wait. CUT_FAIR is the owner's (2026-12-15: "ok lets do 250k for the listing cut
# parameter", 1,000,000 looked at first; 2026-12-16: "400k is the parameter for both for now", OWNER_DECISIONS 253;
# 2026-12-18: "lets increase the buy discount chance parameter and sell 30min discount parameter from 400k to 500k",
# OWNER_DECISIONS 293; 2026-12-21: "lets set the 30min discount factor parameter and the chance discount pamareter to 250k. it
# is currently 500k", OWNER_DECISIONS 308), and so
# is CUT_MOST (same day: "Go to 10%", 6% before; then
# "lets increase it to 15%", "lets increase the cut from 15 to 20%", "lets reduce it from 20% to 10%"; 2026-12-16: "lets increase the cut % from
# 10 to 15%", then "reduce the discount per 30min for listing from 15% as the parameter to 10%"; 2026-12-17: "lets reduce the
# cut from 10% to 8%", then "lets increase the cut discount 30min from 8% to 10%"; OWNER_DECISIONS 234, 240, 242, 246, 253,
# 264, 266, 282)
CUT_EVERY_MIN = 30
CUT_MOST, CUT_FAIR = 0.10, 250_000
BUY_LINE = 0.90       # the buy line: 10% under the lowest other offer of the last OFFERS_MIN minutes, every kind (owner,
#                       2026-12-21: "lets reduce the 60min low and 24h low for items and equipments need to clear from 12.5%
#                       to 10%", OWNER_DECISIONS 308; 12.5% from 2026-12-10, 176)
NEW_CUT_END_H = 120.0  # a new item's cut ends 5 days after its first sale
NEW_DATA_DAYS = 3     # an item first seen in our data's first days was traded all along: not new

# THE TABLE: every number that differs by kind.
#   fair        "lower": min(sales median, quote median / premium), every kind (owner, 2026-12-15: "make it so nx stays
#               consistent with equip scrolls etc where it uses lower of two median quotes / premium and sales as the buying
#               trigger"; OWNER_DECISIONS 250); "blend": S^w x (Q / premium)^(1 - w) (fair_formula), NX's until then
#   premium     how far the kind's quotes run over its next sale: fair_formula.PREMIUM's, fitted with the fair's other
#               numbers (owner, 2026-12-15: "1.06 1.04 1.1 1.09", with the 3x ask cap; OWNER_DECISIONS 216)
#   offers      the minutes of other sellers' offers its credible low reads; None: other sellers' offers never move
#               steps 2 and 3 (NX: no credible low and no cut; owner, 2026-12-10 and 12-11; OWNER_DECISIONS 164, 195)
#   cap         the bid is never over this x the list price: 0.80, every kind (owner: 0.80 since 2026-10-14; equipment 0.75
#               2026-12-13 to 12-14, then "lets do 0.8 for equipments cap to stay consistent with all other items")
#   min_profit  what one unit must bring at our list price, the fee taken (owner, 2026-12-13 and 12-14: 10,000 NX, 20,000
#               scrolls and the rest, 80,000 equipment; star and bullet sets with equipment, 2026-12-14: "equipments
#               stars and bullets are all one grouping ... so min 80k profit")
#   sales       the sales needed before it is bought at its whole bid: of the item (5; owner, 2026-12-13), or of
#               identical copies by other sellers (equipment, 3; owner, 2026-12-14)
#   least       the fewest of those it is bought at all with, at least / sales of the bid and so on up to the whole at
#               sales (sales_share): equipment from 1 identical sale, 1/3 of the bid with 1 and 2/3 with 2 (owner,
#               2026-12-19: "lets just implement the 1/3 2/3 discount but allowed buy trigger going forward for equipments
#               variants"; OWNER_DECISIONS 302); every other kind only at its sales (the same n/5 for items was looked at
#               that day, 4 more buys a week, and not taken)
#   new_cut     a new item's cut (a, h1, b, h2, k): cut(h) = a x 0.5^(h / h1) + b x 0.5^(h / h2) x (1 - (h / 120)^k), h the
#               hours since its first sale (h2 None: the slow part doesn't halve; k None: no easing); None: no cut.
#               Fitted per kind to the median new item's fair a day later (owner, 2026-12-09; research/new_item_cuts)
# No bid curve: every kind's bid is cap x list price and the minimum profit (owner, 2026-12-14: "lets just delete the
# S-curve and have it where min .8 * list_price as a filter and the min profit. for all items", then "again remove all
# S-curve": equipment's too). The curves' history: git, buy_rule.py and equip_feed.py before this file.
KINDS = {
    "NX":        {"fair": "lower", "premium": F.PREMIUM["NX"], "offers": None,    "cap": 0.80, "min_profit": 10_000,
                  "sales": 5, "least": 5, "new_cut": (0.20, 2, 0.16, 16, None)},     # 36 / 15 / 10 / 6 / 2 / 0% at 0 / 6 / 12 / 24 / 48 / 96 h
    "Scroll":    {"fair": "lower", "premium": F.PREMIUM["scroll"], "offers": 60,      "cap": 0.80, "min_profit": 20_000,
                  "sales": 5, "least": 5, "new_cut": (0.56, 3, 0.13, None, 2)},      # 69 / 27 / 16 / 13 / 11 / 5%
    "Use":       {"fair": "lower", "premium": F.PREMIUM["stackable"], "offers": 60,      "cap": 0.80, "min_profit": 20_000,
                  "sales": 5, "least": 5, "new_cut": (0.03, 12, 0.22, 16, None)},    # 25 / 19 / 15 / 9 / 3 / 0%
    "Etc":       {"fair": "lower", "premium": F.PREMIUM["stackable"], "offers": 60,      "cap": 0.80, "min_profit": 20_000,
                  "sales": 5, "least": 5, "new_cut": (0.17, 5, 0.10, 120, 2)},       # 27 / 17 / 12 / 9 / 6 / 2%
    "Stars":     {"fair": "lower", "premium": F.PREMIUM["stackable"], "offers": 60,      "cap": 0.80, "min_profit": 80_000,
                  "sales": 5, "least": 5, "new_cut": None},                          # throwing stars and bullets, one set a slot
    "Equipment": {"fair": "lower", "premium": F.PREMIUM["equipment"], "offers": 24 * 60, "cap": 0.80, "min_profit": 80_000,
                  "sales": 3, "least": 1, "new_cut": (0.51, 1.75, 0.11, None, 8)},   # 62 / 16 / 11 / 11 / 11 / 9%
}
# What an item is (trade_items.item_group, the one place that says so) -> its row. A pet is NX; a Setup item is priced
# as Etc (never bought: not on the buy list); an item the game's table doesn't have is priced as NX (never bought).
GROUP_KIND = {"NX": "NX", "Pet": "NX", "Unknown": "NX", "Scroll": "Scroll", "Use": "Use", "Etc": "Etc", "Setup": "Etc",
              "Throwing Stars": "Stars", "Bullets": "Stars", "Equipment": "Equipment"}
# One-off: the Mystery Palette Exchange Coupon is traded as NX (trade_items.NX_LIKE) but is a Use item in the game, and
# its fair has always been a Use item's (the lower of the two medians, a Use item's premium); the NX floor stands on it.
FAIR_AS = {2430045: "Use"}


def kind(group):
    """The KINDS row of an item of this group (trade_items.item_group's word; the feed row's "group")."""
    return GROUP_KIND.get(group, "NX")


def kind_of(row):
    """A feed row's kind."""
    return kind(row.get("group"))


def fair_kind(item_id, category, is_cash):
    """The kind an item's FAIR is worked out as (step 1), from the game's table (category, is_cash; None: not in it)."""
    import trade_items
    if item_id is not None and int(item_id) in FAIR_AS:
        return FAIR_AS[int(item_id)]
    if category is None and is_cash is None:
        return kind("Unknown")
    return kind(trade_items.item_group(item_id, category, is_cash))


def fair(k, s, ns, q, nq):
    """Step 1. The fair (log10) of a group of kind k from its sales median s and quote median q (log10; None: none) and
    their N's as of now."""
    row = KINDS[k]
    return F.fair(s, ns, q, nq, row["premium"]) if row["fair"] == "blend" else F.fair_min(s, q, row["premium"])


def blend(k, s, ns, q, nq):
    """The blend of the two medians (log10) at kind k's premium: THE fair (the Fair tab's), step 2's higher list fair."""
    return F.fair(s, ns, q, nq, KINDS[k]["premium"])


# THE CHANCE IT SELLS, every kind (owner, 2026-12-13, equipment: "Sales N + quotes N, N/(N+1)"; 2026-12-14: "I think we
# need to toggle the N/N+a, where N = new sales N + Quotes N/20"; every kind since that night, "Yes, all kinds", after
# "chance is not just 1 its just close to 1 for items right"; OWNER_DECISIONS 224): N the sales N as of the newest sale
# plus the quotes N as of the newest quote at the fair's weight (fair_formula.Q_SAY, twenty quotes a sale), both halving
# every day. An item's: the feed row's "chance" (research/lean/feed.build, on the Fair table's N, its "chance_n";
# row_chance); an equipment copy's: its identical copies' (equip_feed.price).
# On its sales in mesos since 2026-12-15 (owner: "so maybe the chance metric is a function of N(sales and quotes) and
# Fair together in a intuitive way?", "simple and intuitive formulation that also accurate represents real sales data";
# on N x fair / (N x fair + 250k): "Yes, every kind"; OWNER_DECISIONS 226; before it N / (N + 0.1), 222; 400k from
# 2026-12-16: "400k is the parameter for both for now", 253; 500k since 2026-12-18: "lets increase the buy discount chance
# parameter and sell 30min discount parameter from 400k to 500k", 293; 250k since 2026-12-21, 308): N x fair is
# about the mesos of it sold in a day, CHANCE_BAR the mesos a day at which the chance is a half. It is N / (N + a) with
# a = CHANCE_BAR / fair: 5 for a 100,000 item, 0.5 for a 1,000,000 one. The fair: step 1's, the one the bid is
# never over (an item's: the feed row's "fair"; an equipment copy's: its "fair_formula")
CHANCE_BAR = 250_000


def chance(ns, nq, fair):
    """The chance it sells, N x fair / (N x fair + CHANCE_BAR): N from its sales N ns and quotes N nq (each as of its
    newest point), fair its fair in mesos (step 1's). No N or no fair: 0."""
    t = ((ns or 0.0) + F.Q_SAY * (nq or 0.0)) * (fair or 0.0)
    return t / (t + CHANCE_BAR) if t > 0 else 0.0


# CHEAP SALES (owner, 2026-12-24, a Black Napoleon sold at 1,439,999 beside offers of 2.3M and up, its fair pulled down by two
# giveaways that morning: "We use the 80% and chance line and anything below that we don't include in sales median";
# OWNER_DECISIONS 328): a sale at or under CHEAP_SALE x the safe price (the lower of the two medians, every sale in) x the
# chance it sells is left out of THE fair's sales median and N, every kind, held items as any other. What we buy on (the lower
# median, the chance) keeps every sale: a price that really falls is not bought at the old one. The line is the one that stood
# at the refresh before the sale; a sale keeps its mark for good. Backtest (~/mm-review-7d/belowbid2, halflife, simpleline).
CHEAP_SALE = 0.80


def cheap_line(k, s, ns, q, nq, n):
    """The line (log10) a sale of kind k is a giveaway at or under, or None (fewer sales, n, than the kind is bought from): s, q
    the medians over every sale and quote (log10; None: none), ns, nq their N's as of the newest point."""
    if s is None or n < KINDS[k]["least"]:
        return None
    low = F.fair_min(s, q, KINDS[k]["premium"])
    c = chance(ns, nq, 10 ** low)
    return low + math.log10(CHEAP_SALE * c) if c > 0 else None


def cheap_marks(k, sales, quotes, half=None, last=90):
    """[whether each sale was a giveaway] of a group's kept sales [(t ms, log price)] by its kept quotes [(t, log price)], both in
    time order, for sales kept from before the rule: each by what came before it here (the newest `last` of them; None before)."""
    out, qi, qs, nq, nqt, ns, nt = [False] * len(sales), 0, [], 0.0, None, 0.0, None
    for i, (t, lp) in enumerate(sales):
        while qi < len(quotes) and quotes[qi][0] < t:
            qs.append(quotes[qi][1])
            nq, nqt = F.add_n(nq, nqt, quotes[qi][0])
            qi += 1
        if i and i >= len(sales) - last:
            s = F.wmedian([x[1] for x in sales[max(0, i - F.keep(F.SALES)):i]], half or F.half_n(ns, F.SALES))
            ln = cheap_line(k, s, ns, F.wmedian(qs[-F.keep(F.QUOTES):], F.half_n(nq, F.QUOTES)) if qs else None, nq, i)
            out[i] = ln is not None and lp <= ln
        ns, nt = F.add_n(ns, nt, t)
    return out


def bargain(k, list_price, chance=1.0):
    """The price at or under which another seller's offer is a bargain, no price to go by (the credible low, the
    cheapest other offer): our buy level on that list price, cap x the list price x the chance it sells, every kind
    alike. The bid's cap line, its minimum profit left out: an offer
    that cheap is a giveaway whether or not it pays us a trip (owner, 2026-12-14: "it should again bargain line fully
    reflect our buy levels"; OWNER_DECISIONS 223; until then equipment's was the higher of our bid and 0.42 x the list
    price x chance, the old S-curve's floor). On the list price as it is, not capped at fair (step 2's line)."""
    return KINDS[k]["cap"] * (list_price or 0.0) * chance


def credible_low(prices, above):
    """The credible low of these offers (each seller's cheapest, any order): the cheapest one over `above` (bargain())
    with another within CL_BAND over it; None without such a pair."""
    return F.credible_low(prices, above, CL_BAND)


def list_fair(k, fair_, blend_=None, credible=None, cheapest=None):
    """Step 2. The careful resale price before step 3's cut, from the formula's fair: the credible low when it is under
    fair; the lower of the blend and the credible low when the credible low and the cheapest other offer (both over
    bargain(k, fair_)) are over fair (owner, 2026-12-13; OWNER_DECISIONS 207); else fair. A kind whose price other
    sellers' offers never move (NX): fair."""
    if KINDS[k]["offers"] is None or not fair_ or credible is None:
        return fair_
    if credible < fair_:
        return credible
    if blend_ and cheapest and cheapest > fair_:
        return min(blend_, credible)
    return fair_


def cut(k, list_fair_, low):
    """Step 3. (the price a buy is judged on, why) for something of this list fair whose lowest other offer of the last
    OFFERS_MIN minutes is low (None: none read). NX: always its list fair (OWNER_DECISIONS 195). Not our store's price
    (list_price)."""
    if not list_fair_ or list_fair_ <= 0:
        return list_fair_, "no fair"
    if KINDS[k]["offers"] is None:
        return list_fair_, "fair: NX lists at fair, whatever another seller offers"
    if not low:
        return list_fair_, f"fair: no other offer read in the {OFFERS_MIN} minutes"
    if low >= list_fair_:
        return list_fair_, "fair: no other offer under it"
    if low >= LIST_UNDER * list_fair_:
        return LIST_UNDER * list_fair_, f"2.5% under fair: another seller's offer under fair in the {OFFERS_MIN} minutes"
    if low <= LIST_MOST_UNDER * list_fair_:
        return LIST_MOST_UNDER * list_fair_, (f"5% under fair: another seller's offer 5% or more under fair in the "
                                              f"{OFFERS_MIN} minutes")
    return low, f"{100 * (1 - low / list_fair_):.1f}% under fair: at another seller's offer in the {OFFERS_MIN} minutes"


# THE STORE'S PRICE (OWNER_DECISIONS 227)
def store_fair(row):
    """What our store lists a feed row's item at for its first CUT_EVERY_MIN minutes: the blend ("blend"); an NX piece's
    fair where the palette floor lifts it over the blend; a row without a blend (an older server's): its fair."""
    return max(row.get("blend") or 0.0, row.get("fair") or 0.0) or None


def store_floor(row):
    """The palette floor an NX piece is never listed under (the feed row's "floor"; a row from before it: its fair, so no
    cut); None for anything else."""
    return row.get("floor", store_fair(row)) if kind_of(row) == "NX" else None


def list_cut(fair_):
    """The share one cut takes off the price of something of this blend."""
    return CUT_MOST * CUT_FAIR / (fair_ + CUT_FAIR)


def cuts_due(stood):
    """How many cuts are due at a set-up. stood: the hours something had stood in our store at each set-up that listed it by
    this rule since its clock began, and last at this one. Never more than one cut a relist (owner, 2026-12-15: "you can't
    have more than 1 cut per relist ... the cut count timer adds as you list it. but once it hits the next cut, you don't
    keep adding on to it until you reslist it at that cut"): the timer stops at CUT_EVERY_MIN minutes, the set-up that takes
    the cut starts it again from 0. 1.2 hours in one opening is one cut, and so is a night."""
    return cut_clock(stood)[0]


def cut_clock(stood):
    """(the cuts due at a set-up, cuts_due; the minutes its timer stands at as the store opens: 0 when this set-up takes one)."""
    n, last = 0, 0.0
    for h in stood:
        if (h - last) * 60 >= CUT_EVERY_MIN - 1e-6:
            n, last = n + 1, h
    return n, (stood[-1] - last) * 60 if stood else 0.0


def list_price(fair_, cuts, floor=None):
    """What our store lists something of this blend at after so many cuts (before rounding): each cut is off the price the
    one before it left, never under floor (store_floor), else with no end (OWNER_DECISIONS 233)."""
    if not fair_ or fair_ <= 0:
        return fair_
    return max(fair_ * (1 - list_cut(fair_)) ** cuts, min(floor or 0.0, fair_))


def low_of(lows):
    """The lowest other offer of the last OFFERS_MIN minutes (price each) in the server's answer for one key ({"30":
    [price each, offers read] or None, "60": ...}: low_offers.Store.lows, POST /api/lows), or None."""
    low = (lows or {}).get(str(OFFERS_MIN))
    return low[0] if low else None


def could_list_at(fair_, price, floor=None):
    """True when a store row at this price can be our listing of something of this blend: the price at some number of cuts
    (list_price). For telling items of one cut-short name apart."""
    if not fair_ or not price or price > fair_:
        return False
    cuts = lambda p: math.log(min(1.0, p / fair_)) / math.log(1 - list_cut(fair_))   # noqa: E731
    top = price + 10 ** max(len(str(int(price))) - 3, 0)   # (store_price rounds down by under this)
    return any(price == store_price(list_price(fair_, n, floor)) for n in range(int(cuts(top)), int(cuts(price)) + 2))


def store_price(p):
    """The price our store shows for a list price p: ROUNDED DOWN to 3 leading digits followed by 9s (owner, 2026-11-27:
    "right now we do 2 digits before 9s. i want 3 now"; always down, 2026-11-16): 188,600 -> 187,999; 1,880,000 ->
    1,879,999; 47,682 -> 47,599; 5,996 -> 5,989; under 1,000 the whole mesos."""
    p = int(p)
    step = 10 ** max(len(str(p)) - 3, 0)
    if step == 1:
        return max(1, p)
    return (p + 1) // step * step - 1          # (the nearest such price at or under p)


def profit(list_price, price, units=1):
    """What units bought at price each bring when our store sells them at list_price (rounded as the store rounds it),
    after the fee."""
    return units * ((1 - FEE) * store_price(list_price) - price)


def first_seen_new(first_seen_ms, data_first_ms):
    """When a new item was first seen (ms), or None for one that isn't new as far as our data tells: first seen in the
    data's first NEW_DATA_DAYS days (the feed's first_seen_ms)."""
    if not first_seen_ms or data_first_ms is None or first_seen_ms <= data_first_ms + NEW_DATA_DAYS * 86_400_000:
        return None
    return first_seen_ms


def new_share(k, first_seen_ms, at_ms):
    """The share of its list price a new item of kind k is bid on at at_ms (owner, 2026-11-25 and 12-09: a new item's
    fair starts high and drifts down for days): 1.0 for an item that isn't new (first_seen_ms None), from 5 days after
    its first sale, or of a kind with no cut."""
    c = KINDS[k]["new_cut"]
    if not first_seen_ms or c is None:
        return 1.0
    h = max(0.0, (at_ms - first_seen_ms) / 3_600_000)
    if h >= NEW_CUT_END_H:
        return 1.0
    a, h1, b, h2, e = c
    slow = b * (0.5 ** (h / h2) if h2 else 1.0) * (1 - (h / NEW_CUT_END_H) ** e if e else 1.0)
    return 1 - a * 0.5 ** (h / h1) - slow


def bid_on(list_price, fair=None):
    """The price step 4 bids on: our list price, never over fair (the formula's fair of step 1, or the feed row's
    "fair", which is no higher; None: our list price). Step 2's blend lifts the list fair over fair, never what we
    pay (owner, 2026-12-14: "our buy trigger is based off of lower of sales and
    quotes/premium median value. and only our listing logic is affected by the blended-fair"; OWNER_DECISIONS 220).
    The credible low and the list cut still lower it with the list price, as before."""
    return fair if fair and list_price and fair < list_price else list_price


def bid(k, list_price, chance=1.0, new=1.0, fair=None):
    """Step 4. The most we pay for one unit of kind k that our store would list at list_price (before rounding; the
    list fair, or the cut one when the server knows another seller's lower offer): the lower of cap x list price x
    chance and what leaves min_profit at our store's price after the fee, both on the list price x new (new_share: a
    new item's cut). 0: never a buy. chance: the chance it sells (row_chance; an equipment copy's, equip_feed.price). fair: the
    formula's fair, the most the list price is taken at (bid_on; None: the list price as it is)."""
    row = KINDS[k]
    lp = (bid_on(list_price, fair) or 0.0) * new
    if lp <= 0:
        return 0.0
    return max(0.0, min(row["cap"] * lp * chance, (1 - FEE) * store_price(lp) - row["min_profit"]))


# An equipment copy of 1 or 2 identical sales by other sellers: this share of the bid (owner, 2026-12-21: "lets set the
# discount for 1 identical sales and 2 identical sales to 1/2 and 3/4 vs the 1/3 and 2/3 that it currently is",
# OWNER_DECISIONS 308; 1/3 and 2/3 from 2026-12-19, 302)
FEW_SHARES = {"Equipment": {1: 0.5, 2: 0.75}}


def sales_share(k, n):
    """The share of the bid paid for one of kind k with n sales (an equipment copy: identical sales by other sellers):
    the whole at the kind's "sales" or more, FEW_SHARES' from its "least" up (equipment: 1/2 with 1 identical sale, 3/4
    with 2; OWNER_DECISIONS 308), else n / sales, 0 under it (never a buy)."""
    row = KINDS[k]
    n = int(n or 0)
    return 1.0 if n >= row["sales"] else FEW_SHARES.get(k, {}).get(n, n / row["sales"]) if n >= row["least"] else 0.0


def share_label(share):
    """A share of the bid as the pages write it: "1/2", "3/4" (a level's why: "cap 1/2")."""
    import fractions
    f = fractions.Fraction(share).limit_denominator(12)
    return f"{f.numerator}/{f.denominator}"


def why_not(k, list_price, price, chance=1.0, new=1.0, fair=None):
    """Why a unit at price is no buy at this list price, in words (None: it is a buy): by whichever of the two lines is
    the bid, the cap or the minimum profit. fair: bid()'s (the bid never on more than it)."""
    row = KINDS[k]
    on = bid_on(list_price, fair)
    lp = (on or 0.0) * new
    if lp <= 0:
        return "no list price for it"
    if not price or price <= 0:
        return "no price read"
    if price <= bid(k, list_price, chance, new, fair):
        return None
    cap = row["cap"] * lp * chance
    new_txt = f", a new item's list price cut {(1 - new) * 100:.0f}%" if new < 1 else ""
    what = "our list price" if on == list_price else "fair"
    if cap <= (1 - FEE) * store_price(lp) - row["min_profit"]:
        return (f"over the bid {cap:,.0f}: {row['cap']:g} x {what} {lp:,.0f}"
                + f" x chance {chance:.2f}" + new_txt)
    return (f"a unit brings {profit(lp, price):,.0f} at {what} {store_price(lp):,}, under the "
            f"{row['min_profit']:,} a unit of {k} needs" + new_txt)


# The owner's hold list (trade_items.held_key: 4 items, held for ever): bought at its share of the item's blend, the
# smoothed fair (the Fair tab's: the feed's "blend"; a copy's, equip_feed.price's "blend"; OWNER_DECISIONS 290), in
# place of the usual rule: no cap, minimum profit, chance, new item's cut, sales count or buy line (owner, 2026-12-18:
# "implement that as our new buy trigger for the 3 held items. so its on the new smoothed fair blend and it is .95x for
# ring and glove and .91x for scepter"; OWNER_DECISIONS 291; same day, 296: "ok lets make it so fondue scepter is 0.95x
# and inkwash is 0.9x smoothed fair for buy trigger"; then 298: "update the held item buy discount factor to .97 for work
# gloves 10 atk 2crit"); then 300: "I want to adjust it so that the buy trigger limit for chocolate scepter and 10atk 2
# crit work gloves are .97x fair blend smoothed. So it is increased. Keep ink name with .9x"); then 303 (2026-12-19):
# "Let's set soft chocolate scepter at .9 as well and we'll keep work gloves at .97". From 2026-12-16 to then
# 0.99 x fair, the lower of the sales
# median and the quote median / premium (252). Replayed on Nov 15 to Dec 18's offers, each copy at its first offer at or
# under the share x the k = 1 blend of the refresh before: the ring 22 copies (4.1M a day), the scepter 9 (6.2M), the
# gloves 8 (7.6M), 17.9M a day in all.
HOLD_BID = 0.90                 # the Soft Chocolate Fondue Scepter (any held item not in HOLD_BIDS; 0.97 from 300, 0.90 from 303, 0.95 from 305, 0.97 from 306, 0.95 from 309, 0.925 from 323, 0.90 since 325)
HOLD_BIDS = {1112223: 0.90,     # the Ink-and-Wash Painting Name Tag Ring (0.90 until 305, 0.95 until 306, 0.97 until 309, 0.95 until 323, 0.925 until 325, 0.90 since)
             2040801: 0.90,     # Gloves Attack Scroll: Intermediate, GFA 60% (held since 316; 0.95 until 323, 0.925 until 325, 0.90 since)
             1082000: 0.97}     # the Work Gloves copy (WATK 10, WDEF 6, CR 2, 0 slots: the only Work Gloves held; 0.97 since 298, kept by 309, 323 and 325)


def held_share(item_id=None):
    """The share of the blend a held item is bought at (HOLD_BIDS, else HOLD_BID)."""
    return HOLD_BIDS.get(int(item_id), HOLD_BID) if item_id is not None else HOLD_BID


def held_bid(blend, item_id=None):
    """The most we pay for a unit of a held item of this blend (0: no blend, never a buy)."""
    return held_share(item_id) * blend if blend and blend > 0 else 0.0


def held_why(price, blend, item_id=None):
    """Why a held item at price each is no buy (None: it is), by held_bid."""
    if not price or price <= 0:
        return "no price read"
    b = held_bid(blend, item_id)
    return None if b and price <= b else (f"over the hold list's bid {b:,.0f}: {held_share(item_id):g} x the blend "
                                          f"{blend or 0:,.0f}")


def row_blend(row):
    """A feed row's blend, the smoothed fair (its "blend"; a feed from before it had one: its fair)."""
    return row.get("blend") or row.get("fair")


def over_line(price, low):
    """Step 5. True when the buy line refuses this price each: over BUY_LINE x the lowest other offer of the last
    OFFERS_MIN minutes (low; None: none known, never refused)."""
    return bool(low) and price > BUY_LINE * low


# A FEED ROW (a non-equipment item): the server's feed gives each item's fair (steps 1 and 2 done: the lower of the
# formula's and the credible low), "list_fair" when step 2 chose the blend, its "group", its sales known ("n_sales"),
# its first sale if it is new ("first_seen_ms") and whether it stacks ("kind": "stackable").
def row_list_fair(row):
    """A feed row's list fair (step 2's answer: what a buy is judged on, not what our store lists at: store_fair)."""
    return row.get("list_fair") or row.get("fair")


def row_chance(row):
    """A feed row's chance it sells (its "chance": research/lean/feed.build's, pricing.chance on the Fair table's N and
    the row's fair); a row without one (a feed from before 2026-12-14 night): 1."""
    c = row.get("chance")
    return 1.0 if c is None else float(c)


def row_price(row, low=None, at_ms=None):
    """{"kind", "list": the list price before rounding (cut when low, the lowest other offer of the last OFFERS_MIN
    minutes, is under the list fair), "step": the cut in words, "new": a new item's share, "chance": row_chance's,
    "bid": on the list price x the chance,
    never over the row's fair (bid_on: its "fair" is the formula's whenever "list_fair" is over it)} of a feed row."""
    import time
    k = kind_of(row)
    lp, step = cut(k, row_list_fair(row), low)
    new = new_share(k, row.get("first_seen_ms"), at_ms or time.time() * 1000)
    c = row_chance(row)
    return {"kind": k, "list": lp, "step": step, "new": new, "chance": c, "bid": bid(k, lp, c, new=new, fair=row.get("fair"))}


def units(row, qty, price, low=None, at_ms=None, item_id=None):
    """THE BUY DECISION for an item (the scraper, the server and the buyer alike): (units of an offer of qty at price
    each to buy, why not when 0, row_price's numbers). The whole offer of a stackable when one unit is a buy (owner,
    2026-10-12: "there should be no limit"), one of anything else; nothing before the kind's `sales` are known (then
    "sales_short": True in the numbers: a buy by its price, waiting for sales). item_id: a held one (trade_items.held_key)
    goes by held_bid on the row's blend alone."""
    p = dict(row_price(row, low, at_ms), sales_short=False)
    import trade_items
    if item_id is not None and trade_items.held_key(item_id):
        p["bid"] = held_bid(row_blend(row), item_id)
        why = held_why(price, row_blend(row), item_id)
        return (0 if why else int(qty) if row.get("kind") == "stackable" else 1), why, p
    why = why_not(p["kind"], p["list"], price, p["chance"], new=p["new"], fair=row.get("fair"))
    if why:
        return 0, why, p
    need = KINDS[p["kind"]]["sales"]
    if row.get("n_sales") is not None and row["n_sales"] < need:
        return 0, f"fewer than {need} sales of the item known ({row['n_sales']})", dict(p, sales_short=True)
    return (int(qty) if row.get("kind") == "stackable" else 1), None, p


def describe():
    """The buy rule in one line (logs, the website)."""
    by = lambda col: ", ".join(f"{k} {KINDS[k][col]:,}" for k in KINDS)   # noqa: E731
    return (f"bid = the lower of cap x our list price x the chance it sells (N x fair / (N x fair + {CHANCE_BAR:,}), "
            f"N = sales N + quotes N / {round(1 / F.Q_SAY)}) and what leaves the minimum "
            f"profit after the {FEE:.0%} fee, on our list price never over fair; "
            f"cap: {by('cap')}; minimum profit a unit: {by('min_profit')}; never over {BUY_LINE:g} x the lowest other "
            f"offer of the last {OFFERS_MIN} minutes; an equipment copy with 1 or 2 identical sales by other sellers at "
            f"{share_label(sales_share('Equipment', 1))} or {share_label(sales_share('Equipment', 2))} of the bid, "
            f"from {KINDS['Equipment']['sales']} the whole")


def self_check():
    assert [sales_share("Equipment", n) for n in (0, 1, 2, 3, 9)] == [0.0, 0.5, 0.75, 1.0, 1.0]   # (OWNER_DECISIONS 308)
    assert [share_label(x) for x in (0.5, 0.75, 1 / 3, 2 / 3)] == ["1/2", "3/4", "1/3", "2/3"]
    assert [sales_share("NX", n) for n in (0, 1, 4, 5)] == [0.0, 0.0, 0.0, 1.0] and sales_share("Etc", None) == 0.0
    assert all(KINDS[k]["least"] == KINDS[k]["sales"] for k in KINDS if k != "Equipment")
    assert store_price(188_600) == 187_999 and store_price(1_880_000) == 1_879_999 and store_price(47_682) == 47_599
    assert store_price(5_996) == 5_989 and store_price(2_809) == 2_809 and store_price(999) == 999 and store_price(0.4) == 1
    assert kind("Pet") == "NX" and kind("Bullets") == "Stars" and kind("Throwing Stars") == "Stars" and kind(None) == "NX"
    assert kind_of({"group": "Scroll"}) == "Scroll" and kind_of({}) == "NX"
    # the kind a fair is worked out as: the game's table, the coupon a Use item, an item not in the table NX
    assert fair_kind(2040000, "Use", 0) == "Scroll" and fair_kind(4000000, "Etc", 0) == "Etc" and fair_kind(2070000, "Use", 0) == "Stars"
    assert fair_kind(1002000, "Equip", 0) == "Equipment" and fair_kind(1002000, "Equip", 1) == "NX" and fair_kind(1, None, None) == "NX"
    assert fair_kind(2430045, "Use", 0) == "Use" and fair_kind(5000000, "Pet", 1) == "NX"
    import math
    lg = math.log10
    assert fair("Scroll", 5.0, 5, 6.0, 50) == 5.0 and abs(fair("Equipment", 6.0, 5, 6.0, 50) - (6.0 - lg(F.PREMIUM["equipment"]))) < 1e-12
    assert fair("NX", 5.0, 5, 6.0 + lg(1.1), 50) == 5.0 and abs(fair("NX", 6.0, 5, 5.0 + lg(1.1), 50) - 5.0) < 1e-12   # (the lower)
    assert blend("NX", 5.0, 5, 6.0 + lg(1.1), 50) == F.fair(5.0, 5, 6.0 + lg(1.1), 50, 1.1) > 5.0   # (what our store lists at)
    # step 2: the credible low under fair; the blend when the credible low and the cheapest offer are over fair; NX never
    assert list_fair("Scroll", 100_000, 120_000, 90_000, 85_000) == 90_000
    assert list_fair("Scroll", 100_000, 120_000, 130_000, 125_000) == 120_000 and list_fair("Scroll", 100_000, 140_000, 130_000, 125_000) == 130_000
    assert list_fair("Scroll", 100_000, 120_000, 130_000, 95_000) == 100_000 and list_fair("Scroll", 100_000, None, 130_000, 125_000) == 100_000
    assert list_fair("Scroll", 100_000, 120_000, None, None) == 100_000 and list_fair("NX", 100_000, 120_000, 90_000, 85_000) == 100_000
    assert credible_low([100, 115], 0) == 100 and credible_low([100, 116], 0) is None and credible_low([5_000, 70_000, 75_000], 54_191) == 70_000
    # step 3: 2.5% under an offer below the list fair, at the offer between 2.5% and 5%, never more than 5%; NX never
    assert cut("Scroll", 1_000_000, 999_999)[0] == 975_000 and cut("Scroll", 1_000_000, 1_000_000)[0] == 1_000_000
    assert cut("Etc", 1_000_000, 960_000)[0] == 960_000 and cut("Equipment", 1_000_000, 1)[0] == 950_000
    assert cut("Stars", 1_000_000, None)[0] == 1_000_000 and cut("NX", 85_524, 65_000)[0] == 85_524 and cut("Use", 0, 5)[1] == "no fair"
    assert low_of({"30": [5, 1], "60": [4, 2]}) == 4 and low_of({"30": [5, 1], "60": None}) is None and low_of(None) is None
    # the store's price: the blend, then 10% x 500k / (blend + 500k) off a cut, with no end but an NX piece's floor
    assert store_fair({"fair": 100_000, "blend": 120_000}) == 120_000 and store_fair({"fair": 100_000}) == 100_000 and store_fair({}) is None
    assert abs(list_cut(100_000) - 0.1 * 5 / 7) < 1e-12 and abs(list_cut(250_000) - 0.05) < 1e-12 and abs(list_cut(1_000_000) - 0.02) < 1e-12
    assert list_price(250_000, 0) == 250_000 and abs(list_price(250_000, 1) - 237_500) < 1e-6 and abs(list_price(250_000, 2) - 225_625) < 1e-6
    assert abs(list_price(100_000, 50) - 2459.0) < 1 and list_price(100_000, 50, 85_000) == 85_000 and list_price(100_000, 0, 110_000) == 100_000
    assert list_price(None, 3) is None and list_price(0, 3) == 0
    assert [cuts_due(x) for x in ([0], [0, 0.49], [0, 0.5], [0, 0.4, 0.8, 1.2, 1.3], [0, 7.0], [0, 0.6, 1.1, 1.5, 1.7])] == [0, 0, 1, 2, 1, 3]
    assert [cuts_due(x) for x in ([0, 1.2], [0, 1.2, 1.6], [0, 1.2, 1.7], [9.0])] == [1, 1, 2, 1]   # (the timer from 0 at each cut)
    nx = {"group": "NX", "fair": 90_000, "blend": 80_000}
    assert store_fair(nx) == 90_000 and store_floor(nx) == 90_000 and store_floor(dict(nx, floor=73_000)) == 73_000
    assert store_floor(dict(nx, floor=None)) is None and store_floor({"group": "Scroll", "fair": 5, "floor": 4}) is None
    assert all(could_list_at(250_000, store_price(list_price(250_000, n))) for n in range(40)) and not could_list_at(250_000, 264_999)
    assert not could_list_at(250_000, 243_499) and not could_list_at(250_000, 174_999) and could_list_at(250_000, store_price(list_price(250_000, 90))) and not could_list_at(None, 5) and not could_list_at(5, None)
    assert could_list_at(90_000, 72_999, 73_000) and not could_list_at(90_000, store_price(70_000), 73_000)
    # the chance: N x fair / (N x fair + the bar), N the sales N + the quotes N / 20: a half at the bar's mesos a day
    assert abs(chance(1, 20, CHANCE_BAR / 2) - 0.5) < 1e-12 and abs(chance(3, 0, 1_000_000) - 3e6 / (3e6 + CHANCE_BAR)) < 1e-12
    assert chance(0, 0, 1_000_000) == 0.0 and chance(3, 0, 0) == 0.0 and chance(3, 0, None) == 0.0
    assert chance(8.5, 0, 6_540_000) > 0.99 and 0.6 < chance(5, 0, 88_000) < 0.65   # (a 6.5M piece at N 8.5; an 88k one at N 5: 0.64)
    assert KINDS["Use"]["premium"] == F.PREMIUM["stackable"] and KINDS["Equipment"]["premium"] == F.PREMIUM["equipment"]
    # step 4: the lower of cap x list price and the minimum profit's price; equipment x its chance
    assert bid("Scroll", 1_000_000) == 800_000 and bid("NX", 100_000) == 80_000 and bid("Equipment", 1_000_000, 0.5) == 400_000
    assert bid("Scroll", 50_000) == 0.97 * 49_999 - 20_000 and bid("Scroll", 20_000) == 0 and bid("NX", 0) == 0
    assert bid("Stars", 300_000) == 0.97 * 299_999 - 80_000 and bid("Equipment", 300_000, 0.9) == 0.97 * 299_999 - 80_000
    assert bid("NX", 1_000_000, 0.5) == 400_000 and bid("Scroll", 1_000_000, 0.9) == 720_000   # (every kind's chance)
    assert row_chance({}) == 1.0 and row_chance({"chance": 0.9}) == 0.9 and row_chance({"chance": 0.0}) == 0.0
    assert row_price({"group": "Scroll", "fair": 1_000_000, "chance": 0.9}, at_ms=0)["bid"] == 720_000
    assert units({"group": "Scroll", "fair": 1_000_000, "chance": 0.9, "kind": "stackable"}, 3, 720_001, at_ms=0)[0] == 0
    # where each line decides: NX under ~59k of list price the profit, over it the cap; equipment under ~471k (chance 1)
    assert bid("NX", 58_000) < 0.8 * 58_000 and bid("NX", 60_000) == 48_000
    assert bid("Equipment", 460_000) < 368_000 and bid("Equipment", 480_000) == 384_000
    assert why_not("NX", 100_000, 80_000) is None and "over the bid 80,000" in why_not("NX", 100_000, 80_001)
    assert "under the 20,000" in why_not("Scroll", 50_000, 30_000) and "chance 0.50" in why_not("Equipment", 1_000_000, 400_001, 0.5)
    # a new item: its list price cut by its kind's curve; none for stars, none 5 days on
    h = 3_600_000
    assert new_share("NX", None, 0) == 1.0 and new_share("Stars", 1, 2) == 1.0 and new_share("NX", 1, 1 + 120 * h) == 1.0
    assert abs(new_share("NX", 1, 1) - 0.64) < 1e-9 and abs(new_share("Equipment", 1, 1) - 0.38) < 1e-9
    assert abs(new_share("Scroll", 1, 1) - 0.31) < 1e-9 and 0.80 < new_share("NX", 1, 1 + 6 * h) < 0.90
    assert abs(bid("NX", 100_000, new=0.64) - 0.8 * 64_000) < 1e-6 and "cut 36%" in why_not("NX", 100_000, 60_000, new=0.64)
    assert first_seen_new(None, 0) is None and first_seen_new(5, 0) is None and first_seen_new(4 * 86_400_000, 0) == 4 * 86_400_000
    # step 5
    assert over_line(905, 1_000) and not over_line(900, 1_000) and not over_line(905, None)
    # the hold list: 0.90 x the blend for the ring 1112223, the scepter 1702048 and GFA 60% 2040801, 0.97 x for the Work Gloves copy 1082000
    # (OWNER_DECISIONS 325), nothing else
    ring = {"fair": 10_000_000, "blend": 11_000_000, "group": "NX", "n_sales": 0, "first_seen_ms": None}
    assert units(ring, 1, 9_900_000, item_id=1112223)[:2] == (1, None) and units(ring, 1, 9_900_001, item_id=1112223)[0] == 0
    assert units(ring, 1, 9_900_000, item_id=1702048)[:2] == (1, None) and units(ring, 1, 9_900_001, item_id=1702048)[0] == 0
    assert abs(held_bid(11_000_000, 1082000) - 10_670_000) < 1e-6 and abs(held_bid(11_000_000, 1112223) - 9_900_000) < 1e-6
    assert [held_share(i) for i in (1112223, 1702048, 2040801, 1082000)] == [0.90, 0.90, 0.90, 0.97]
    assert units(dict(ring, blend=None), 1, 9_000_000, item_id=1112223)[0] == 1   # (no blend in the row: its fair)
    assert units(ring, 1, 9_500_000)[0] == 0   # (the usual rule: under 5 sales known, never at the hold list's bid)
    # a feed row: the whole offer of a stackable, one of a piece, none under the sales needed or over the bid
    row = {"fair": 100_000, "group": "Scroll", "kind": "stackable", "n_sales": 9}
    assert units(row, 3, 90_000, item_id=2040801)[0] == 3 and units(row, 3, 90_001, item_id=2040801)[0] == 0   # (held: the whole stack)
    assert units(row, 7, 70_000)[0] == 7 and units(row, 7, 78_000)[0] == 0 and units(dict(row, n_sales=4), 7, 1)[0] == 0
    assert units(dict(row, n_sales=4), 7, 1)[2]["sales_short"] and not units(dict(row, n_sales=4), 7, 78_000)[2]["sales_short"]
    # the bid never over fair: a list fair over it (the blend) lifts the list price, not the bid; under it, the bid follows
    assert bid_on(120_000, 100_000) == 100_000 and bid_on(90_000, 100_000) == 90_000 and bid_on(120_000, None) == 120_000
    assert bid("Scroll", 1_200_000, fair=1_000_000) == 800_000 and bid("Equipment", 1_000_000, 0.5, fair=500_000) == 200_000
    over = dict(row, fair=1_000_000, list_fair=1_200_000)
    assert units(over, 7, 800_000)[0] == 7 and units(over, 7, 800_001)[0] == 0
    assert units(over, 7, 1)[2]["list"] == 1_200_000 and units(over, 7, 1)[2]["bid"] == 800_000
    assert units(over, 7, 800_001)[1] == "over the bid 800,000: 0.8 x fair 1,000,000 x chance 1.00"
    assert units(dict(over, list_fair=900_000), 7, 1)[2]["bid"] == 720_000   # (a list fair under fair: the bid on it)
    assert "fewer than 5 sales" in units(dict(row, n_sales=4), 7, 1)[1] and "under the 20,000" in units(dict(row, n_sales=4), 7, 78_000)[1]
    assert units(dict(row, group="NX", kind="NX piece"), 7, 80_000)[0] == 1
    assert units(dict(row, list_fair=120_000), 7, 76_999)[0] == 7 and units(dict(row, list_fair=120_000), 7, 77_000)[0] == 0   # (bid on fair)
    assert units(row, 7, 74_000)[0] == 7 and units(row, 7, 74_000, low=96_000)[0] == 0 and units(row, 7, 74_000, low=96_000)[2]["list"] == 96_000   # (the cut list price)
    assert units(dict(row, group="NX", kind="NX piece"), 1, 78_000, low=90_000)[0] == 1   # (NX: no cut)
    assert units(dict(row, first_seen_ms=1), 7, 30_000, at_ms=1)[0] == 0 and units(dict(row, first_seen_ms=1), 7, 5_000, at_ms=1)[0] == 7
    assert "cap" in describe()
    print("pricing self-check ok")


if __name__ == "__main__":
    self_check()
