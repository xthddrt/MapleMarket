"""The Equipment tab's buy rule for the live buyer (owner, 2026-11-21: "make sure that our actual buy triggers fully
represent everything we see in the deviations tab and equipment tab. whatever those logic would have said to bought we
buy and rest we dont"). The same numbers as review/equip_deviation.html, from the table
research/optimize/export_equip_deviation.py writes with the equipment model (equip_feed.json, served at /api/equip-feed):

  a copy's group: same item, same stats (the tooltip's, data.py's TIP) and same enhancement slots left (cells.py)
  n    = of its group's last 20 sales (the table holds only those; owner, 2026-11-24), the other sellers', other copies'
  fair = n >= 3: fair_formula.py's, the one formula of every item (owner, 2026-12-07: "lets keep this one formula. lets
         implement this across all aspects of the code. including fair, buy triggers, sell listing"):
         S^w x (Q / 1.10)^(1 - w), w = Ns / (Ns + 10 Nq / (Nq + 30)); S the weighted median of those sales (half every
         Ns / 8 sales, 3 at least), Ns the group's sales counted with a 4-day half-life (the table's, less the ones
         left out), Q and Nq the group's quote median and N from the table (first-scan asks, the server's refresh).
         A table without the quote side: S. Until 2026-12-07 half the weighted median of those sales (half every 5)
         and half the 10th percentile of 3+ live asks.
         An ask over 10x the sales median is no offer to match or undercut (c1, sell; owner, 2026-11-25: a Fish Spear
         with two of its three asks at 100,000,000,000)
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
# IDENT_MIN: the identical sales by other sellers a copy's group needs. 2 since the one-formula fair (owner, 2026-12-07:
# "lets choose 2+ identical sales with new fair and 60k minimum for fair as the equipment buying requirements. of course
# 15k profit and excluding the ones in the list of not traded"; 3 before): in 14 days 5 buys from 2-sale groups made
# +3.9M with no loser; 13 from 1-sale groups lost 7.5M net, the worst the highest fairs, so no fair floor saves them.
IDENT_MIN, IDENT_HL, MIN_ASKS, ASK_Q = 2, 5, 3, 10    # (the other three were the fair
# before 2026-12-07's, half every 5 sales and the 10th percentile of 3+ asks: only its replays in research/ read them)
MIN_FAIR, CONS_N = 60_000, 10                         # (the tab's MIN_FAIR and CONS_N; 60,000 since 2026-11-28, owner: "i
# want to make each trip worthwhile": under it a trip made ~32k and its copy took ~13 h to sell, scrolls ~47k in under an
# hour; was 40,000, which NX pieces and star sets keep: buyer.PIECE_MIN_FAIR)
STOOD_D = 3                                           # the buy cap's asks: each copy's latest listing, read in this many days
ASK_MAX = 10                                          # an ask over this many times the sales' weighted median: no offer
import fair_formula as F
import buy_rule as _BR   # (its cap: the S-curves' own, 0.80 x our list price; buy_rule imports nothing at load)
CURVE = {"lo": 0.4239, "hi": 0.8148, "mid": 383_592, "g": 3.4832, "cap": _BR.S_CEILING}   # the cheapest 3.5% of price / base
#  on the NEW fair (fair_formula, live 2026-12-08), under the 0.80 cap, every identical sale and the cheapest quarter of
#  each item's listings under base, all the data 11-10 to 12-07, each priced as the PCs held it (owner, 2026-12-08: "Build
#  3.5%"; OWNER_DECISIONS 100; research/scurve_refit/2026-12-08). Replay of 24.3 days: 297 buys, +77.0M at our list, 3
#  losing, 22 never resold (0.8M paid); the curve before it on the new fair 305, +77.8M, 3, 24. Was the cheapest 3% of price / base,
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


def price(group, seller, serial, now_ms=None, ours=()):
    """{n, na, fair, c1, sell, stood, fair_used, bid, newest, stale, n3, demand, raw} of a copy of this group (fair, c1
    and stood after the demand discount, DEMAND_K: `demand` its factor, n3 the identical sales in the last DEMAND_D days,
    raw the three before it; s_med, s_n, q_med, q_n, s_w: the formula's four numbers and the sales median's share)
    (the table's {"s": [[price,
    seller, serial, t]] its sales in time order (t: ms; newest: the latest t of those counted, None without times), "a":
    [[price, seller, serial]] its live asks, "w": the same of the copies listed in the last STOOD_D days and not seen sold,
    each at its latest listing; "s0": its sales before those of "s", for the sales median alone (a group whose N asks
    for more than the last 20); "ns", "nt": its sales N and that N's time; "q", "nq", "nqt": its quote median, N and
    time}) offered by seller, or None under IDENT_MIN sales. ours: the serial keys of copies that are no sale, offer or
    unsold copy to price by (store.equip_fair: the ones we hold). now_ms: now (a test's)."""
    skip = (set(ours) | {serial_key(serial)}) - {None}   # (the table's too, below: one made before 2026-11-22 holds whole serials)
    other = lambda s, c: s != seller and serial_key(c) not in skip   # noqa: E731
    used = [(p, t) for p, s, c, *t in group["s"] if other(s, c)]
    sales = [p for p, _ in used]
    n = len(sales)
    if n < IDENT_MIN:
        return None
    now = time.time() * 1000 if now_ms is None else now_ms
    v, N = value([(p, t[0] if t else None) for p, t in used], now)
    # the formula's sales side: N of the sales counted here, and of the group's sales older than the table's rows
    ns = N
    if group.get("ns") is not None:
        ns += max(0.0, F.n_at(group["ns"], group["nt"], now) - value([(r[0], r[3] if len(r) > 3 else None) for r in group["s"]], now)[1])
    # (the median's window: at a high N the formula asks for more than the table's last 20, its "s0" rows before them)
    older = [math.log10(p) for p, s, c, *_ in group.get("s0", ()) if other(s, c)]
    # (its half-life from N as of the group's newest sale, as the server and the research take it: a quiet group's
    #  median stays where its last sale left it; faded to now it shrank the window: 1,000,000 to 400,000 in 8 quiet days)
    nt = group.get("nt")
    if nt is None:
        nt = max((t[0] for _, t in used if t), default=None)
    n_new = ns if nt is None else ns * 2 ** (max(0.0, now - nt) / F.HALF_MS)
    s_med = F.wmedian(older + [math.log10(p) for p in sales], F.half_n(n_new, F.SALES))
    q, nq = group.get("q"), F.n_at(group.get("nq") or 0.0, group.get("nqt"), now)
    fair = F.fair(s_med, ns, math.log10(q) if q else None, nq, F.PREMIUM["equipment"])
    asks = [math.log10(p) for p, s, c in group["a"] if other(s, c)]
    asks = [a for a in asks if a <= s_med + math.log10(ASK_MAX)]
    times = [t[0] for _, t in used if t]
    n3 = sum(t > now - DEMAND_D * 86_400_000 for t in times) if len(times) == n else None   # (a table without times: no cut)
    d = 1 - DEMAND_K / math.sqrt(1 + n3) if n3 is not None else 1.0
    raw = {"fair": 10 ** fair, "c1": round(10 ** min(asks)) if asks else None}
    fair = raw["fair"] * d
    c1 = round(raw["c1"] * d) if asks else None
    stood = [p for p, s, c in group.get("w", ()) if other(s, c)]
    raw["stood"] = min(stood) if stood else None
    stood = round(raw["stood"] * d) if stood else None
    # the buy rule: what we expect to get, our list fair (no higher than the cheapest unsold copy) x the chance it sells
    chance = N / (N + CHANCE_A)
    expect = lambda f: (min(f, raw["stood"]) if raw["stood"] is not None else f) * chance   # noqa: E731
    b0 = share(expect(fair)) * expect(fair)   # (the bid on fair before the rival cap: an ask at or under it is a bargain)
    match = [10 ** a * d for a in asks if 10 ** a > b0]   # (an ask we would buy ourselves: a bargain, no offer)
    sell = min(fair, min(match)) if match and n < CONS_N else fair
    base = expect(sell)
    bid = share(base) * base
    return {"n": n, "na": len(asks), "fair": fair, "c1": c1, "sell": sell, "stood": stood, "n3": n3, "demand": d, "raw": raw,
            "value": v, "N": N, "chance": chance, "base": base, "fair_used": base, "bid": bid,
            "s_med": 10 ** s_med, "s_n": ns, "q_med": q, "q_n": nq, "s_w": F.weight(ns, nq) if q else 1.0}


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
        return False, f"fewer than {IDENT_MIN} identical sales", None
    p = price(group, seller, serial, now_ms)
    if p is None:
        return False, f"fewer than {IDENT_MIN} identical sales by other sellers", None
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
    assert price(g, "x", None)["n"] == 3 and price(g, "a", None) is not None and price(g, "a", "03") is not None
    assert price({"s": g["s"][:3], "a": []}, "a", "03") is None   # (one sale left: under IDENT_MIN)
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
    # the one formula (fair_formula.py): the table's quote side pulls the fair to Q / 1.10 by w = Ns / (Ns + 10 Nq / (Nq + 30));
    # a table without it: the sales median
    fq = {"s": [[100_000, "a", "01", 0], [100_000, "b", "02", 0], [100_000, "c", "03", 0]], "a": [], "ns": 3.0, "nt": 0,
          "q": 220_000, "nq": 30.0, "nqt": 0}
    p, w = price(fq, "x", None, now_ms=0), 3 / (3 + 10 * 30 / 60)
    assert abs(p["s_w"] - w) < 1e-12 and abs(p["fair"] - 100_000 ** w * 200_000 ** (1 - w)) < 1e-3 and p["q_med"] == 220_000
    assert round(price({k: v for k, v in fq.items() if k not in ("q", "nq", "nqt")}, "x", None, now_ms=0)["fair"]) == 100_000
    # Ns: the group's sales older than the table's rows count (the table's N over its rows'), the ones left out don't;
    # the copies we hold (ours) are left out as the offering seller's are
    assert abs(price(dict(fq, ns=10.0), "x", None, now_ms=0)["s_n"] - 10) < 1e-9
    four = dict(fq, s=fq["s"] + [[900_000, "x", "04", 0]], ns=11.0)
    for q in (price(four, "x", None, now_ms=0), price(four, "y", None, now_ms=0, ours={"04"}), price(four, "y", "04", now_ms=0)):
        assert abs(q["s_n"] - 10) < 1e-9 and q["n"] == 3 and round(q["s_med"]) == 100_000
    assert price(four, "y", None, now_ms=0)["n"] == 4
    # a busy group (N 200: the median's window 120): the table's rows before its last 20 ("s0") count for the sales median,
    # so 9 bargains among the last 20 don't halve it (Work Gloves, order 1834, 2026-12-07: 505k by 20 rows, 836k by 120);
    # every other number is of the last 20 as before
    busy = {"s": [[800_000, "a", f"{i:02d}", 0] for i in range(11)] + [[250_000, "b", f"{i:02d}", 0] for i in range(11, 20)],
            "a": [], "ns": 200.0, "nt": 0}
    assert round(price(busy, "x", None, now_ms=0)["s_med"]) == 250_000
    busy["s0"] = [[800_000, "c", f"1{i:02d}", 0] for i in range(100)]
    p = price(busy, "x", None, now_ms=0)
    assert round(p["s_med"]) == 800_000 and p["n"] == 20 and abs(p["N"] - 20) < 1e-9
    assert round(price(busy, "x", None, now_ms=8 * 86_400_000)["s_med"]) == 800_000   # (8 quiet days: the same median)
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
