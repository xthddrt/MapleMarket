"""SINCE 2026-12-01 (owner: "Yes, build it"): a copy's fair is the champion fair every item has (price below) and it is
bought by the N / (N + A) - C rule (buy_rule.py, 'equip'); the description that follows is the rule before, kept for its
history. The constants it names that price() no longer reads: CURVE, CHANCE_A, CONS_N, STOOD_D, ASK_MAX, DEMAND_K.

The Equipment tab's buy rule for the live buyer (owner, 2026-11-21: "make sure that our actual buy triggers fully
represent everything we see in the deviations tab and equipment tab. whatever those logic would have said to bought we
buy and rest we dont"). The same numbers as review/equip_deviation.html, from the table
research/optimize/export_equip_deviation.py writes with the equipment model (equip_feed.json, served at /api/equip-feed):

  a copy's group: same item, same stats (the tooltip's, data.py's TIP) and same enhancement slots left (cells.py)
  n    = of its group's last 20 sales (the table holds only those; owner, 2026-11-24), the other sellers', other copies'
  fair = n >= 3: half the weighted median of those sales (each weighing half as much as the one 5 sales newer) and half
         the 10th percentile of 3+ live asks of its group by other sellers (fewer: the sales alone), in logs; an ask
         over 10x that weighted median is no offer and left out (owner, 2026-11-25: a Fish Spear priced 69,357 from
         11,000 sales because two of its three asks were 100,000,000,000; backtest of 15 days: no buy changed)
  sell = what the copy is worth to sell (our store's price, an order's fair): under 10 identical sales, the lower of fair
         and the cheapest identical copy another seller lists now; else fair. An ask at or under our own bid on the fair
         is a bargain (bought, by us too), not an offer to match (owner, 2026-11-26: "i thought we always list or have a
         fair price of an equipment item as the lower of fair and lowest asking"; on 39,979 sales of 6 days the copies
         with under 10 sales sold 9.6% under fair and 5.0% under this, the miss the same 20%; with 10+ sales the cheapest
         ask is a worse price than fair, 20% against 12.7%: buyers don't find the cheapest copy)
  stood = the cheapest identical copy another seller listed in the last 3 days that we haven't seen sold: each copy at its
         latest listing, whoever lists it now, at its latest price (owner, 2026-11-26: "we should definately factor in
         offers. unsold and current")
  (fair, c1, sell and stood above x the demand cut 1 - 0.14 / sqrt(1 + the group's sales in the 3 days before): the
  list side, store.equip_fair, as the owner keeps it: "lets keep it this way", 2026-11-28)

THE BUY RULE: the scrolls' and NX pieces' rule, bid = min(S(fair), 0.80) x fair, on what we expect to get (owner,
2026-11-28: "the 0.8 cap is suppose to be for what final listed price/buy price minimum discount is"; "i like how in the
scrolls and nx situation it all can be shown in 1 graph"; "yes build it and implement it everywhere"):
  N      = those sales' weights summed, each weighing 0.5 ^ (its age in days / 4): the group's recent sales
  chance = N / (N + 2): even odds at two recent sales (one 33%, six 75%, twenty 91%); thin groups cut hard, busy ones
           hardly (owner, 2026-11-28: "i again want to avoid all the bad sales like SAI or Serpant's tongue which has a
           low N value"; "we'll do 4d n+2")
  base   = min(sell, the cheapest unsold copy's price) x chance: what our store would list it at, times the chance it sells
  buy    = n >= 3, sell >= 60,000, price <= min(0.80, S(base)) x base: never over 80% of what we expect to get (exactly
           80% of our list fair for a group that always sells, as scrolls and NX). S = the cheapest 2% of the mesos of
           price / base, fitted under the 0.80 cap on every identical sale and the cheapest quarter of each item's offers
           under it, sell 60k+: 0.30 + 0.54 / (1 + (419,784 / base)^4.93), so 0.30 x base to ~200k, 0.38 at 300k, 0.80
           from ~700k. The rival cap's "bargain" (an ask we'd buy ourselves) is judged on the bid on fair before that cap.
  research/equip_scrolled/assess_2026-11-28_listed/ (onegraph.py, onegraph_score.txt, three_graphs.py): replayed on every
  listing and price cut of 10.7 days, 36 buys, +10.16M (the value-based base of e6c787b: 39, +10.43M; 38 of its buys the
  same with the floor on the value), none losing or unresold; at bids x 1.5 none losing, 1 never resold (0.40M). The
  base was, from e6c787b that day, min(the sales' age-weighted median, stood) x chance: its 0.80 cap 24-79% of our list
  price on our 35 buys. Spread, quartile, half-lives of 3 to 8 days and N + 0.5 to N + 6 tried.

Pure Python: the scraping PCs run it on every equipment offer."""
import json
import math
import time

TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}   # (research/equip_scrolled/build.py)
IDENT_MIN, IDENT_HL, MIN_ASKS, ASK_Q = 3, 5, 1, 10    # (the champion: 1+ ask, 2026-12-01; was 3; ask_comp's 10th)
MIN_FAIR, CONS_N = 0, 10                              # (no least fair since 2026-12-01: C decides; was 60,000 from 2026-11-28, owner: "i
# want to make each trip worthwhile": under it a trip made ~32k and its copy took ~13 h to sell, scrolls ~47k in under an
# hour; was 40,000, which NX pieces and star sets keep: buyer.PIECE_MIN_FAIR)
STOOD_D = 3                                           # the buy cap's asks: each copy's latest listing, read in this many days
ASK_MAX = 10                                          # an ask over this many times the sales' weighted median: no offer
CURVE = {"lo": 0.3001, "hi": 0.8444, "mid": 419_784, "g": 4.932, "cap": 0.80}   # the cheapest 2% of price / base, fitted
#  under the 0.80 cap on the list-fair base (research/equip_scrolled/assess_2026-11-28_listed/onegraph.py, 2026-11-28).
#  Was 0.3001 / 0.8461 / 426,220 / 4.912 on e6c787b's value base; 0.28 / 1.06 / 3,578,400 / 1.63 on the old fair used
#  (OWNER_DECISIONS 62)
HALF_D, CHANCE_A = 4, 2        # the buy rule: a sale's weight halves every HALF_D days; chance = N / (N + CHANCE_A)
#  (MIN_FAIR is on sell, our list fair, since 2026-11-28 evening: one fair to buy and to sell; on the value that morning)
DEMAND_K, DEMAND_D = 0.14, 3   # the demand discount (the list side's): fair x (1 - DEMAND_K / sqrt(1 + identical sales in the last DEMAND_D
# days)), -14% with none, -10% with 1, -7% with 3, -3% at the table's 20 (owner, 2026-11-28: "slow selling ones are fair
# less"; 45,967 sales: a group's middle sale against its fair 0.86 with none, 0.90, 0.92, 0.94 at 3-5, 0.97 at 12-29; out
# of sample 0.99-1.02 of the discounted fair at every count). The cheapest other listing and the cheapest unsold copy are
# cut the same way where they count (owner: "i also want to undercut rivals ... i really don't want to hold inventory")
STALE_H, STALE_N = 24, 3   # (the old buy rule's stale cap, gone 2026-11-28: only its replays in research/ read these)


def key_of(final, left):
    """The group key of a copy: its stats {short name: value} and slots left (cells.py's cell)."""
    return json.dumps([sorted(final.items()), left])


def copy_key(stats):
    """The group key from a copy's stats as the shop reader gives them (a dict or its JSON), or None (no slots left
    read). The same parse as cells.parse."""
    if not stats:
        return None
    s = json.loads(stats) if isinstance(stats, str) else stats
    left = s.get("Remaining Enhancements")
    left = left.get("value") if isinstance(left, dict) else None
    if left is None:
        return None
    return key_of({TIP[k]: v["value"] for k, v in s.items() if k in TIP and isinstance(v, dict)
                   and isinstance(v.get("value"), (int, float))}, left)


def wmedian(v, w):
    """cells.wmedian: the value where the weights, the values sorted, first reach half."""
    pairs = sorted(zip(v, w))
    half, c = sum(w) / 2, 0.0
    for x, wt in pairs:
        c += wt
        if c >= half:
            return x
    return pairs[-1][0]


def percentile(v, q):
    """numpy.percentile's default (linear)."""
    v = sorted(v)
    pos = (len(v) - 1) * q / 100
    lo = math.floor(pos)
    return v[lo] + (v[min(lo + 1, len(v) - 1)] - v[lo]) * (pos - lo)


def value(sales, now_ms=None):
    """(value, N) of identical sales [(price, t ms or None)]: the weighted median, each sale weighing 0.5 ^ (its age in days
    / HALF_D) (one without its time: 1), N those weights summed; None for none."""
    if not sales:
        return None
    now = time.time() * 1000 if now_ms is None else now_ms
    w = [0.5 ** (max(0.0, now - t) / (HALF_D * 86_400_000)) if t is not None else 1.0 for _, t in sales]
    return wmedian([p for p, _ in sales], w), sum(w)


def share(fair):
    """The bid / fair at this fair used: the S, never over the cap."""
    return min(CURVE.get("cap", 9.0), CURVE["lo"] + (CURVE["hi"] - CURVE["lo"]) / (1 + (CURVE["mid"] / fair) ** CURVE["g"]))


def serial_key(serial):
    """A copy's serial as every reading of it has it: its first 10 hex digits. The readings of 2026-11-15 to 11-18 hold
    '000000' and those 10 (the serial read 3 bytes early, until packet_shop's fix of 11-18; tools/repair_serials.py was
    never run on them): 86,534 of those are the first 10 of a later reading's serial, and no two of 764,644 full
    serials share theirs (2026-11-22). Until then a copy read in both forms was two copies: 1,027 sales counted the
    copy's own earlier sale as another copy's."""
    if not serial:
        return serial
    return serial[6:] if serial.startswith("000000") else serial[:10]


HL_MIN, HL_SHARE, S_DAY_MS = 5.0, 0.1, 86_400_000   # the champion's S: half weight every H sales back, H = max(5, a tenth of
#                                                   the group's sales in the day before), over its last max(6 H, 20) sales
W_ASK, ASK_FAR = 0.5, math.log10(5.0)              # fair = 0.5 S + 0.5 A, A counted within S / 5 .. S x 5, else fair = S


def price(group, seller, serial, now_ms=None):
    """{n, na, fair, sell, c1, N, chance, base, fair_used, bid, value, H, stood, demand, n3, raw} of a copy of this group,
    or None under IDENT_MIN sales: THE CHAMPION FAIR (owner, 2026-12-01: "i want equipment and nx and scrolls and etc to
    all have the exact same fair price formula"; research/fairprice/unified/README.md), the same as every other item's
    on the Fair tab:
        S    = the weighted middle of the group's last max(6 H, 20) sales, each weighing half as much every H sales back,
               H = max(5, a tenth of its sales in the day before)
        A    = the 10th percentile of the group's live asks, counted in full within S / 5 .. S x 5 and ignored outside
               (owner, 2026-12-01: "lets actually do .2x to 5x for the fully allowed range"; was held within S / 1.5 .. S x 1.5)
        fair = 0.5 S + 0.5 A (logs) with such an ask, else S; 3+ sales needed
    Only the copy itself is left out (its serial), not its seller's other sales and copies. The buy fair and the list
    fair are this one number (sell = fair): no demand discount, cheapest-ask cap or unsold-copy cap (all 2026-11-26 to
    12-01). N: the group's sales each weighing half as much every HALF_D days (the table's n4 at its snapshot, decayed
    to now; a table without it: the sales it holds); bid: the highest price the N / (N + A) - C rule buys a copy at
    (buy_rule.rule_bid, 'equip'). group: the table's {"s": [[price, seller, serial, t ms]] its sales in time order,
    "a": [[price, seller, serial]] its live asks, "n4", "n4_ms"}. seller: not used (kept for the callers)."""
    import buy_rule
    serial = serial_key(serial)   # (the table's too, below: one made before 2026-11-22 holds whole serials)
    used = [(p, t[0] if t else None) for p, s, c, *t in group["s"] if p and p > 0 and (serial is None or serial_key(c) != serial)]
    n = len(used)
    if n < IDENT_MIN:
        return None
    now = time.time() * 1000 if now_ms is None else now_ms
    times = [t for _, t in used if t is not None]
    day = sum(now - S_DAY_MS < x <= now for x in times) if len(times) == n else 0
    H = max(HL_MIN, HL_SHARE * day)
    y = [math.log10(p) for p, _ in used][-int(max(6 * H, 20)):]
    S = wmedian(y, [0.5 ** ((len(y) - 1 - k) / H) for k in range(len(y))])
    asks = [math.log10(p) for p, s, c in group["a"] if p and p > 0 and (serial is None or serial_key(c) != serial)]
    A = percentile(asks, ASK_Q) if len(asks) >= MIN_ASKS else None
    if A is not None and abs(A - S) <= ASK_FAR:
        fair = 10 ** ((1 - W_ASK) * S + W_ASK * A)
    else:   # (no ask, or the 10th percentile 5 x off the sales: a scam or mistaken listing, ignored)
        fair = 10 ** S
    if group.get("n4") is not None and group.get("n4_ms") is not None:
        N = float(group["n4"]) * 0.5 ** (max(0.0, now - group["n4_ms"]) / (HALF_D * 86_400_000))
    else:
        N = value(used, now)[1]
    bid = buy_rule.rule_bid("equip", fair, N, 1)
    c1 = round(10 ** min(asks)) if asks else None
    return {"n": n, "na": len(asks), "fair": fair, "sell": fair, "c1": c1, "N": N, "chance": buy_rule.rule_share("equip", N),
            "base": fair, "fair_used": fair, "bid": bid, "value": 10 ** S, "H": H, "stood": None, "demand": 1.0, "n3": None,
            "raw": {"fair": fair, "c1": c1, "stood": None}}


def decide(table, item_id, stats, price_each, seller, serial, now_ms=None):
    """(buy?, why, the price dict or None) for one equipment copy offered at price_each (now_ms: now, for a test): the
    N / (N + A) - C rule on the copy's champion fair (price above)."""
    import buy_rule
    key = copy_key(stats)
    if key is None:
        return False, "its stats or slots left not read", None
    group = ((table.get("items") or {}).get(str(item_id)) or {}).get(key)
    if group is None:
        return False, "fewer than 3 identical sales", None
    p = price(group, seller, serial, now_ms)
    if p is None:
        return False, "fewer than 3 identical sales (the copy itself left out)", None
    if price_each > p["bid"]:
        return False, (f"over the bid {p['bid']:,.0f} (fair {p['fair']:,.0f}, N {p['N']:.1f}: 0.80 x fair x N / (N + "
                       f"{buy_rule.RULE_A['equip']:g}) less C {buy_rule.RULE_C[buy_rule.ACCOUNTS]['equip']:,})"), p
    return True, "the N / (N + A) - C rule buys it", p


def self_check():
    import buy_rule
    assert copy_key({"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}, "Type": "Bow"}) == \
        key_of({"WATK": 7}, 0)
    assert wmedian([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0 and percentile([1.0, 2.0, 3.0, 4.0], 10) == 1.3
    # S: four sales by order (no times: H 5), the newest weighing most: 300; no asks: fair = S
    g = {"s": [[100, "a", "01"], [200, "b", "02"], [300, "c", "03"], [400, "x", "04"]], "a": []}
    p = price(g, "x", None)
    assert p["n"] == 4 and abs(p["fair"] - 300) < 1e-6 and p["sell"] == p["fair"] and p["H"] == 5
    assert price(g, "x", "04")["n"] == 3 and price(g, "x", "03")["n"] == 3 and price(g, "a", "03")["n"] == 3   # (only the copy left out)
    assert price({"s": g["s"][:3], "a": []}, "x", "03") is None   # (under 3 sales)
    # an ask: 0.5 S + 0.5 A (logs), A counted within S / 5 .. S x 5, ignored outside; the copy's own ask left out
    p = price(dict(g, a=[[150, "q", "09"]]), "x", None)
    assert abs(p["fair"] - math.sqrt(300 * 150)) < 1e-6 and p["c1"] == 150 and p["na"] == 1   # (S / 2: in full; was held at S / 1.5)
    assert abs(price(dict(g, a=[[280, "q", "09"]]), "x", None)["fair"] - math.sqrt(300 * 280)) < 1e-6
    assert abs(price(dict(g, a=[[280, "q", "09"]]), "x", "09")["fair"] - 300) < 1e-6
    assert abs(price(dict(g, a=[[1_400, "q", "09"]]), "x", None)["fair"] - math.sqrt(300 * 1_400)) < 1e-6   # (4.7 x: in full)
    assert abs(price(dict(g, a=[[1_600, "q", "09"]]), "x", None)["fair"] - 300) < 1e-6   # (5.3 x: ignored)
    assert abs(price(dict(g, a=[[50, "q", "09"]]), "x", None)["fair"] - 300) < 1e-6   # (1 / 6: ignored)
    # a busy group: H = a tenth of the day's sales; the window max(6 H, 20)
    D_ = 86_400_000
    busy = {"s": [[1_000, f"s{k}", f"{k:03}", 10 * D_ - (200 - k) * 60_000] for k in range(200)] + [[9_000_000, "z", "999", 10 * D_ - 1]], "a": []}
    p = price(busy, "x", None, now_ms=10 * D_)
    assert abs(p["H"] - 20.1) < 1e-9 and abs(p["fair"] - 1_000) < 1e-6   # (a fat finger among 120 sales moves nothing)
    # N: the weights 0.5 ^ (age days / HALF_D) summed; the table's n4 decayed to now when it has one
    t = {"s": [[100_000, "a", "01", 0], [100_000, "b", "02", 4 * D_], [100_000, "c", "03", 8 * D_]], "a": []}
    p = price(t, "x", None, now_ms=8 * D_)
    assert abs(p["N"] - (0.25 + 0.5 + 1)) < 1e-12
    assert abs(price(dict(t, n4=10.0, n4_ms=8 * D_), "x", None, now_ms=12 * D_)["N"] - 5.0) < 1e-12
    # the rule: bid = 0.80 x fair x N / (N + A) - C; a copy at the bid is bought, one mesos over isn't
    A, C = buy_rule.RULE_A["equip"], buy_rule.RULE_C[buy_rule.ACCOUNTS]["equip"]
    assert abs(p["bid"] - max(0.0, 0.8 * 100_000 * 1.75 / (1.75 + A) - C)) < 1e-6
    key = key_of({"WATK": 7}, 0); st_ = {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
    big = {"s": [[1_000_000, "a", "01", 8 * D_], [1_000_000, "b", "02", 8 * D_], [1_000_000, "c", "03", 8 * D_]], "a": []}
    q = price(big, "x", None, now_ms=8 * D_)
    assert decide({"items": {"1": {key: big}}}, 1, st_, q["bid"], "x", None, now_ms=8 * D_)[0]
    ok, why, _ = decide({"items": {"1": {key: big}}}, 1, st_, q["bid"] + 1, "x", None, now_ms=8 * D_)
    assert not ok and why.startswith("over the bid")
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
