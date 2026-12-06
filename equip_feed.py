"""The Equipment tab's buy rule for the live buyer (owner, 2026-11-21: "make sure that our actual buy triggers fully
represent everything we see in the deviations tab and equipment tab. whatever those logic would have said to bought we
buy and rest we dont"). The same numbers as review/equip_deviation.html, from the table
research/optimize/export_equip_deviation.py writes with the equipment model (equip_feed.json, served at /api/equip-feed):

  a copy's group: same item, same stats (the tooltip's, data.py's TIP) and same enhancement slots left (cells.py)
  n    = of its group's last 20 sales (the table holds only those; owner, 2026-11-24), the other sellers', other copies'
  fair = n >= 3: half the weighted median of those sales (each weighing half as much as the one 5 sales newer) and half
         the 10th percentile of 3+ live asks of its group by other sellers (fewer: the sales alone), in logs; an ask
         over 10x that weighted median is no offer and left out (owner, 2026-11-25: a Fish Spear priced 69,357 from
         11,000 sales because two of its three asks were 100,000,000,000; backtest of 15 days: no buy changed).
         Sales only for some hours of 2026-12-06, then as before (owner: "we need to have functionally the previous
         one again"; "Yes, blend back"): on that day's table the two fairs were over 5% apart on 8% of the copies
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
import os
import time

TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}   # (research/equip_scrolled/build.py)
IDENT_MIN, IDENT_HL, MIN_ASKS, ASK_Q = 3, 5, 3, 10    # (model.py IDENT_MIN / IDENT_HL / MIN_ASKS; ask_comp's 10th)
MIN_FAIR, CONS_N = 60_000, 10                         # (the tab's MIN_FAIR and CONS_N; 60,000 since 2026-11-28, owner: "i
# want to make each trip worthwhile": under it a trip made ~32k and its copy took ~13 h to sell, scrolls ~47k in under an
# hour; was 40,000, which NX pieces and star sets keep: buyer.PIECE_MIN_FAIR)
STOOD_D = 3                                           # the buy cap's asks: each copy's latest listing, read in this many days
ASK_MAX = 10                                          # an ask over this many times the sales' weighted median: no offer
import buy_rule as _BR   # (its cap: the S-curves' own, 0.80 x our list price; buy_rule imports nothing at load)
CURVE = {"lo": 0.4303, "hi": 0.8858, "mid": 408_123, "g": 3.3806, "cap": _BR.S_CEILING}   # the cheapest 3% of price / base,
#  fitted under the 0.78 cap on every identical sale and the cheapest quarter of each group's listings under its base, all
#  the data (11-15 to 12-03) at DEMAND_K 0.08 (owner, 2026-12-04: "3%, N/(N+2), K 0.08", after "i feel like we are too
#  selective"; OWNER_DECISIONS 83; research/scurve_refit/equip_shares.py). Replay of 16.2 days: 139 buys, +24.2M at our
#  list, no losing buy, 6 never resold (0.48M paid), 22 slots at most; the 2% curve before it 95 buys, +20.7M, 0, 3.
#  Was the cheapest 2% under the 0.80 cap: 0.3001 / 0.8444 / 419,784 / 4.932 (onegraph.py, 2026-11-28).
#  Was 0.3001 / 0.8461 / 426,220 / 4.912 on e6c787b's value base; 0.28 / 1.06 / 3,578,400 / 1.63 on the old fair used
#  (OWNER_DECISIONS 62)
HALF_D, CHANCE_A = 4, 2        # the buy rule: a sale's weight halves every HALF_D days; chance = N / (N + CHANCE_A)
#  (MIN_FAIR is on sell, our list fair, since 2026-11-28 evening: one fair to buy and to sell; on the value that morning)
# No demand discount since 2026-12-06 (owner: "remove the demand cut"): DEMAND_K 0, the factor 1. On all 50,058 equipment
# sales with a 60k+ sales fair, 11-11 to 12-06, the fitted K was 0 on the 3-day count and on N, by mesos and by count; from
# N 8 up copies sold at their fair, and under it a few % below in November and above since; K 0.08 left the middle sale
# 4.7% over the cut fair (research/scurve_refit/demand_cut_n_all.py). CURVE above was fitted with K 0.08 in its base.
# Before, K 0.08:
DEMAND_K, DEMAND_D = 0.0, 3    # (was 0.08) the demand discount (the list side's): fair x (1 - DEMAND_K / sqrt(1 + identical sales in the last DEMAND_D
# days)), -8% with none, -6% with 1, -4% with 3, -2% at the table's 20 (owner, 2026-12-04: "3%, N/(N+2), K 0.08"; refit on
# 43,697 sales 11-11 to 12-03, research/scurve_refit/demand_cut*.py: the K whose cut fair each group's middle sale meets,
# fitted on the first 60% of the days and checked on the rest, 1.89% off against 0.14's 4.12%; a fair term in it gained
# nothing; the thin groups' discount shrank after 11-28). Was 0.14 from 2026-11-28 (owner: "slow selling ones are fair
# less"; 45,967 sales: a group's middle sale against its fair 0.86 with none, 0.90, 0.92, 0.94 at 3-5, 0.97 at 12-29; out
# of sample 0.99-1.02 of the discounted fair at every count). The cheapest other listing and the cheapest unsold copy are
# cut the same way where they count (owner: "i also want to undercut rivals ... i really don't want to hold inventory")
STALE_H, STALE_N = 24, 3   # (the old buy rule's stale cap, gone 2026-11-28: only its replays in research/ read these)
# Equipment too little traded to buy (owner, 2026-12-02: "for the filter lets build this at 2M and just one time remove all
# the currently filtered equipments out of the tradable list. but not a recurring updated one. i'll manually update it when i
# want"): the items in equip_excluded.json, made once by tools/equip_exclude.py (under 2,000,000 mesos of market sales in the
# 14 days before 2026-12-02, all variants together), never bought here. Made again only by hand; no file: none excluded.
EXCLUDED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "equip_excluded.json")
_excluded = [None, ""]   # (the items, and why: the file's cutoff, window and date)


def excluded():
    """{item_id: [name, mesos, sales]} of the equipment never bought (equip_excluded.json; {} without it)."""
    if _excluded[0] is None:
        try:
            with open(EXCLUDED_FILE, encoding="utf-8") as f:
                d = json.load(f)
            _excluded[0] = {int(k): v for k, v in d["excluded"].items()}
            _excluded[1] = (f"under {d.get('cutoff_mesos', 0):,} mesos traded in the {d.get('days', 0):g} days before "
                            f"{str(d.get('made', ''))[:10]}")
        except (OSError, ValueError, KeyError):
            _excluded[0] = {}
    return _excluded[0]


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


def price(group, seller, serial, now_ms=None):
    """{n, na, fair, c1, sell, stood, fair_used, bid, newest, stale, n3, demand, raw} of a copy of this group (fair, c1
    and stood after the demand discount, DEMAND_K: `demand` its factor, n3 the identical sales in the last DEMAND_D days,
    raw the three before it) (the table's {"s": [[price,
    seller, serial, t]] its sales in time order (t: ms; newest: the latest t of those counted, None without times), "a":
    [[price, seller, serial]] its live asks, "w": the same of the copies listed in the last STOOD_D days and not seen sold,
    each at its latest listing}) offered by seller, or None under IDENT_MIN sales. now_ms: now (a test's)."""
    serial = serial_key(serial)   # (the table's too, below: one made before 2026-11-22 holds whole serials)
    used = [(p, t) for p, s, c, *t in group["s"] if s != seller and (serial is None or serial_key(c) != serial)]
    sales = [p for p, _ in used]
    n = len(sales)
    if n < IDENT_MIN:
        return None
    y = [math.log10(p) for p in sales]
    s5 = wmedian(y, [0.5 ** ((n - 1 - k) / IDENT_HL) for k in range(n)])
    asks = [math.log10(p) for p, s, c in group["a"] if s != seller and (serial is None or serial_key(c) != serial)]
    asks = [a for a in asks if a <= s5 + math.log10(ASK_MAX)]
    fair = 0.5 * s5 + 0.5 * percentile(asks, ASK_Q) if len(asks) >= MIN_ASKS else s5
    now = time.time() * 1000 if now_ms is None else now_ms
    times = [t[0] for _, t in used if t]
    n3 = sum(t > now - DEMAND_D * 86_400_000 for t in times) if len(times) == n else None   # (a table without times: no cut)
    d = 1 - DEMAND_K / math.sqrt(1 + n3) if n3 is not None else 1.0
    raw = {"fair": 10 ** fair, "c1": round(10 ** min(asks)) if asks else None}
    fair = raw["fair"] * d
    c1 = round(raw["c1"] * d) if asks else None
    stood = [p for p, s, c in group.get("w", ()) if s != seller and (serial is None or serial_key(c) != serial)]
    raw["stood"] = min(stood) if stood else None
    stood = round(raw["stood"] * d) if stood else None
    # the buy rule: what we expect to get, our list fair (no higher than the cheapest unsold copy) x the chance it sells
    v, N = value([(p, t[0] if t else None) for p, t in used], now)
    chance = N / (N + CHANCE_A)
    expect = lambda f: (min(f, raw["stood"]) if raw["stood"] is not None else f) * chance   # noqa: E731
    b0 = share(expect(fair)) * expect(fair)   # (the bid on fair before the rival cap: an ask at or under it is a bargain)
    match = [10 ** a * d for a in asks if 10 ** a > b0]   # (an ask we would buy ourselves: a bargain, no offer)
    sell = min(fair, min(match)) if match and n < CONS_N else fair
    base = expect(sell)
    bid = share(base) * base
    return {"n": n, "na": len(asks), "fair": fair, "c1": c1, "sell": sell, "stood": stood, "n3": n3, "demand": d, "raw": raw,
            "value": v, "N": N, "chance": chance, "base": base, "fair_used": base, "bid": bid}


# The base copy of these items (the game's own stats, every upgrade slot left) is bought at any list fair, under MIN_FAIR
# too; their other copies only at MIN_FAIR or more, as any equipment (owner, 2026-12-05: "for the two equipments, it is
# the base versions and any versions that has fair of 60k or higher"; research/untraded_items: busy items, 2,297 and 2,710
# sales a week, whose base copies list at ~55k and ~62k). Their game data: Pansy Earrings 3 CD, 35 MDEF, 5 MP, 5 slots;
# Blue Sauna Robe 1 STR / DEX / INT / LUK, 10 HP, 10 MP, 75 WDEF, 10 slots (tests/test_added_items_2026_12_05.py checks it).
BASE_ANY_FAIR = {
    1032012: key_of({"CD": 3, "MDEF": 35, "MP": 5}, 5),                                              # Pansy Earrings
    1050010: key_of({"DEX": 1, "HP": 10, "INT": 1, "LUK": 1, "MP": 10, "STR": 1, "WDEF": 75}, 10),   # Blue Sauna Robe
}


def decide(table, item_id, stats, price_each, seller, serial, now_ms=None):
    """(buy?, why, the price dict or None) for one equipment copy offered at price_each (now_ms: now, for a test). An
    excluded item (equip_excluded.json) never: no price dict either, as for a copy the table doesn't price (the buyer's
    NPC check still sees it: buyer.npc_offer)."""
    if int(item_id) in excluded():
        return False, f"too little traded ({_excluded[1]}: equip_excluded.json)", None
    key = copy_key(stats)
    if key is None:
        return False, "its stats or slots left not read", None
    group = ((table.get("items") or {}).get(str(item_id)) or {}).get(key)
    if group is None:
        return False, "fewer than 3 identical sales", None
    p = price(group, seller, serial, now_ms)
    if p is None:
        return False, "fewer than 3 identical sales by other sellers", None
    if p["sell"] < MIN_FAIR and BASE_ANY_FAIR.get(int(item_id)) != key:   # (the owner's base copies: at any fair)
        return False, f"our list fair {p['sell']:,.0f} under {MIN_FAIR:,}", p
    if price_each > p["bid"]:
        return False, (f"over the bid {p['bid']:,.0f} (our list fair {p['sell']:,.0f}, chance {p['chance']:.2f} on {p['N']:.1f} "
                       f"recent sales, base {p['base']:,.0f})"), p
    return True, "the Equipment tab's rule buys it", p


def self_check():
    assert copy_key({"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}, "Type": "Bow"}) == \
        key_of({"WATK": 7}, 0)
    assert wmedian([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0 and percentile([1.0, 2.0, 3.0, 4.0], 10) == 1.3
    g = {"s": [[100, "a", "01"], [200, "b", "02"], [300, "c", "03"], [400, "x", "04"]], "a": []}
    assert price(g, "x", None)["n"] == 3 and price(g, "a", None) is not None and price(g, "a", "03") is None
    # the unsold copies of the last days cap the buy limit, never the fair nor the price to sell at; the copy's own seller's
    # and its own reading don't count
    g = {"s": [[750_000, "a", "01"], [750_000, "b", "02"], [650_000, "c", "03"]], "a": [],
         "w": [[199_999, "d", "04"], [150_000, "e", "05"]]}
    p = price(g, "x", None)
    # (a table without sale times: each sale weighs 1, N = 3, chance 3 / (3 + CHANCE_A))
    assert p["fair"] > 700_000 and p["stood"] == 150_000 and p["value"] == 750_000 and abs(p["chance"] - 3 / (3 + CHANCE_A)) < 1e-12
    assert abs(p["base"] - 150_000 * 3 / (3 + CHANCE_A)) < 1e-6 and p["fair_used"] == p["base"] and p["bid"] < 150_000 * 0.3
    assert p["sell"] == p["fair"]
    assert price(g, "e", None)["stood"] == 199_999 and price(g, "x", "05")["stood"] == 199_999
    assert price({"s": g["s"], "a": []}, "x", None)["stood"] is None
    fish = {"s": [[10_999, f"s{k}", f"{k:02}"] for k in range(15)], "a": [[20_000, "a", "a1"], [100_000_000_000, "b", "b1"],
                                                                     [111_111_111_111, "c", "c1"]]}
    p = price(fish, "x", None)   # (the two parked asks left out: under 3 asks, the sales alone)
    assert p["na"] == 1 and round(p["fair"]) == 10_999 and p["c1"] == 20_000   # (a table without "w": as before)
    # to sell: under 10 sales the lower of fair and the cheapest live ask, an ask we'd buy ourselves left out (the Steel
    # Slain of 2026-11-26: five sales, fair 1,299,999, an identical copy listed at 949,999)
    slain = {"s": [[1_299_999, "a", "01"], [999_999, "b", "02"], [2_149_999, "c", "03"], [1_300_000, "d", "04"], [299_999, "e", "05"]],
             "a": [[949_999, "SkyJ", "05"]], "w": [[949_999, "SkyJ", "05"]]}
    p = price(slain, "Growths", "06")
    assert round(p["fair"]) == 1_299_999 and p["sell"] == 949_999 and p["value"] == 1_299_999
    assert abs(p["base"] - 949_999 * 5 / (5 + CHANCE_A)) < 1e-6   # (to buy: the cheapest unsold copy, times the chance)
    # an ask at or under our own bid is a bargain (we'd buy it ourselves): no rival to undercut; over it, one
    p = price(dict(slain, a=[[300_000, "x", "07"]], w=[]), "Growths", "06")
    assert p["bid"] > 300_000 and p["sell"] == p["fair"]
    p = price(dict(slain, a=[[300_000, "x", "07"]], w=[[300_000, "x", "07"]]), "Growths", "06")   # (it stood unsold: our bid falls under it)
    assert p["bid"] < 300_000 and round(p["sell"]) == 300_000 and abs(p["base"] - 300_000 * 5 / (5 + CHANCE_A)) < 1e-6
    many = dict(slain, s=slain["s"] * 2)                           # (10 sales: the fair alone to sell at)
    assert price(many, "Growths", "06")["sell"] == price(many, "Growths", "06")["fair"]
    # the buy value by age: each sale weighs half as much every HALF_D days; N the weights summed (the seller's own sale and
    # copy left out); a table without times: each 1
    H_, D_ = 3_600_000, 86_400_000
    g = {"s": [[100_000, "a", "01", 0], [220_000, "b", "02", 3 * D_], [180_000, "c", "03", 6 * D_], [210_000, "d", "04", 6 * D_],
               [50_000, "x", "05", 6 * D_]], "a": []}
    key = key_of({"WATK": 7}, 0)
    tab = {"items": {"1": {key: g}}}
    st_ = {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
    p = price(g, "x", None, now_ms=6 * D_)   # (the 100,000 six days old, the 220,000 three: half the weight reached at 210,000)
    n6 = 0.5 ** (6 / HALF_D) + 0.5 ** (3 / HALF_D) + 2
    assert p["value"] == 210_000 and abs(p["N"] - n6) < 1e-12 and abs(p["chance"] - n6 / (n6 + CHANCE_A)) < 1e-12
    assert abs(p["base"] - p["sell"] * n6 / (n6 + CHANCE_A)) < 1e-6 and abs(p["bid"] - share(p["base"]) * p["base"]) < 1e-6
    assert round(p["sell"]) == round(210_000 * (1 - DEMAND_K / math.sqrt(3)))   # (our list fair: 2 sales in the 3 days before)
    later = price(g, "x", None, now_ms=12 * D_)   # (six days on: every weight down alike, the value the same, the chance down)
    assert later["value"] == 210_000 and abs(later["N"] - n6 * 0.5 ** (6 / HALF_D)) < 1e-12 and later["bid"] < p["bid"]
    assert decide(tab, 1, st_, p["bid"], "x", None, now_ms=6 * D_)[0]
    ok, why, q = decide(tab, 1, st_, p["bid"], "x", None, now_ms=12 * D_)
    assert not ok and why.startswith("over the bid") and f"chance {later['chance']:.2f}" in why and q is not None
    assert price({"s": [r[:3] for r in g["s"]], "a": []}, "x", None)["N"] == 4   # (no times: each sale 1)
    # the owner's case: a +10 attack Work Gloves 9 days after its last sale, offered at 3M on a fair of 28.5M: still bought
    wg = {"s": [[33_000_000, "a", "01", 0], [28_499_999, "b", "02", 1], [26_499_999, "c", "03", 2], [26_400_000, "d", "04", 3],
                [29_999_999, "e", "05", 4]], "a": []}
    # the list side's demand discount (owner, 2026-11-28): by the identical sales of the last 3 days, on the fair, the
    # cheapest other listing and the cheapest unsold copy alike; a table without times: none
    ts = {"s": [[100_000, "a", "01", 1 * D_], [100_000, "b", "02", 2 * D_], [100_000, "c", "03", 3 * D_]],
          "a": [[90_000, "r", "09"]], "w": [[80_000, "q", "08"]]}
    p0, p3 = price(ts, "x", None, now_ms=10 * D_), price(ts, "x", None, now_ms=3.5 * D_)
    d0, d3 = 1 - DEMAND_K, 1 - DEMAND_K / 2   # (none in 3 days; 3: sqrt(1 + 3) = 2)
    assert p0["n3"] == 0 and abs(p0["demand"] - d0) < 1e-9 and round(p0["fair"]) == round(100_000 * d0) and p0["raw"]["fair"] > 99_999
    assert p0["c1"] == round(90_000 * d0) and round(p0["sell"]) == round(90_000 * d0) and p0["stood"] == round(80_000 * d0)
    assert p0["raw"] == {"fair": p0["raw"]["fair"], "c1": 90_000, "stood": 80_000}
    assert p3["n3"] == 3 and abs(p3["demand"] - d3) < 1e-9 and round(p3["fair"]) == round(100_000 * d3) and p3["c1"] == round(90_000 * d3)
    assert price({"s": [r[:3] for r in ts["s"]], "a": ts["a"]}, "x", None)["demand"] == 1.0
    # the 60k floor on our list fair: 66,000 sales, cut for 3 sales in 3 days (4% at K 0.08), are over it; 56,000 ones not
    low = {"s": [[66_000, "a", "01", 1 * D_], [66_000, "b", "02", 2 * D_], [66_000, "c", "03", 3 * D_]], "a": []}
    assert decide({"items": {"1": {key: low}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)[0]
    lower = {"s": [[56_000, "a", "01", 1 * D_], [56_000, "b", "02", 2 * D_], [56_000, "c", "03", 3 * D_]], "a": []}
    ok, why, _ = decide({"items": {"1": {key: lower}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)
    assert not ok and "under 60,000" in why
    # the cap: never a bid over 0.80 x fair used, however high the S runs (owner, 2026-11-27); so never over 0.80 x our
    # list fair (owner, 2026-11-28 evening)
    assert share(1e9) == CURVE["cap"] and share(40_000) < CURVE["cap"]
    for grp in (g, slain, ts, wg, many):
        q = price(grp, "x", None, now_ms=216 * H_)
        assert q["bid"] <= CURVE["cap"] * q["sell"] + 1e-6 and q["fair_used"] == q["base"]
    # the owner's case: 9 days after its 5 sales (N 5 x 0.5 ^ (9 / HALF_D)) still a buy at 3M on a value of 28.5M
    p = price(wg, "x", None, now_ms=216 * H_)
    n9 = 5 * 0.5 ** (9 / HALF_D)
    assert p["value"] == 28_499_999 and abs(p["N"] - n9) < 1e-6 and abs(p["chance"] - n9 / (n9 + CHANCE_A)) < 1e-6
    assert p["bid"] > 3_000_000 and decide({"items": {"1": {key: wg}}}, 1, st_, 3_000_000, "x", None, now_ms=216 * H_)[0]
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
