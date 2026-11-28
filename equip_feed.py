"""The Equipment tab's buy rule for the live buyer (owner, 2026-11-21: "make sure that our actual buy triggers fully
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
  fair used = the lower of sell and the cheapest identical copy another seller listed in the last 3 days that we haven't
         seen sold: each copy at its latest listing, whoever lists it now, at its latest price (the buy limit only: most of
         the cheap ones were bought unseen, so it is no price to sell at; owner, 2026-11-26: "we should definately factor
         in offers. unsold and current", after a Steel Slain bought at 499,999 on a fair of 1,299,999 from five 3-day-old
         sales while an identical copy, relisted, had stood from 1,210,000 down to 950,000 for 2.3 days. Before, since
         2026-11-25: a copy only at its first listing, 6 h to 3 days old, and never once it had sold. 6 days' backtest:
         32 buys for +5.65M, 1 losing; before 35 for +5.71M, 1 losing; with no cap 84, 26 losing)
         When the newest of those sales is over 24 h old, fair used is at most the lowest of the last 3 of them
         (owner, 2026-11-27, instead of refusing a copy with no sale in 48 h: "there are some items which sell few in
         between but is a huge opportunity ... work gloves +10 attack"; research/equip_scrolled/assess_2026-11-26/eq_n.py,
         eq_o.py, eq_p.py: on 72,501 listed copies of 11-15 to 11-25 fair is 0.96 of the next sales when the newest sale is
         under 24 h old, 0.83-0.87 when older, and a buy at our bid on it loses 3.4% of the time, 1.2% on the lowest of the
         last 3 (no better on 5 or 20, which only cut the bid); replayed buys: the same +10.02M, and 2 copies that never
         resold (The Nine Dragons 799,999, a Meba) not bought. A table without sale times: no such cap)
  buy  = n >= 3, fair >= 60,000, price <= min(0.80, 0.28 + 0.78 / (1 + (3,578,400 / fair used)^1.63)) x fair used (the
         cheapest 2% of the mesos, fitted under the 0.80 cap, owner 2026-11-27: "i like the fit of C"; that morning 2.5% on a
         0.20 floor: 0.20 + 0.55 / (1 + (971,269 / fair used)^1.47); before, the cheapest 2%, floor 0.25: 0.25 + 0.50 /
         (1 + (1,097,637 / fair used)^1.90))

Pure Python: the scraping PCs run it on every equipment offer."""
import json
import math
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
CURVE = {"lo": 0.28, "hi": 1.06, "mid": 3_578_400, "g": 1.63, "cap": 0.80}   # (the tab's FITTED: the cheapest 2%,
#  fitted under the 0.80 cap, owner 2026-11-27, "i like the fit of C: fit with the cap in the fit. at 2%" (OWNER_DECISIONS
#  62; research/optimize/scurve_cap_fit.py): the bid is min(cap, the S); was, that morning, 2.5% on a 0.20 floor,
#  0.75 top: 971,269 / 1.47; before that 0.25 / 1,097,637 / 1.90, the 2% fit of 11-21)
DEMAND_K, DEMAND_D = 0.14, 3   # the demand discount: fair x (1 - DEMAND_K / sqrt(1 + identical sales in the last DEMAND_D
# days)), -14% with none, -10% with 1, -7% with 3, -3% at the table's 20 (owner, 2026-11-28: "slow selling ones are fair
# less"; 45,967 sales: a group's middle sale against its fair 0.86 with none, 0.90, 0.92, 0.94 at 3-5, 0.97 at 12-29; out
# of sample 0.99-1.02 of the discounted fair at every count). The cheapest other listing and the cheapest unsold copy are
# cut the same way where they count (owner: "i also want to undercut rivals ... i really don't want to hold inventory")
STALE_H, STALE_N = 24, 3                              # newest sale older than this: fair used at most the lowest of the last STALE_N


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
    match = [10 ** a * d for a in asks if 10 ** a > share(fair) * fair]   # (an ask we would buy ourselves: a bargain, no offer)
    sell = min(fair, min(match)) if match and n < CONS_N else fair
    stood = [p for p, s, c in group.get("w", ()) if s != seller and (serial is None or serial_key(c) != serial)]
    raw["stood"] = min(stood) if stood else None
    stood = round(raw["stood"] * d) if stood else None
    fu = min(sell, stood) if stood is not None else sell
    newest = max(times, default=None)
    stale = newest is not None and now - newest > STALE_H * 3_600_000
    if stale:
        fu = min(fu, min(sales[-STALE_N:]))
    return {"n": n, "na": len(asks), "fair": fair, "c1": c1, "sell": sell, "stood": stood, "fair_used": fu, "bid": share(fu) * fu,
            "newest": newest, "stale": stale, "n3": n3, "demand": d, "raw": raw}


def decide(table, item_id, stats, price_each, seller, serial, now_ms=None):
    """(buy?, why, the price dict or None) for one equipment copy offered at price_each (now_ms: now, for a test)."""
    key = copy_key(stats)
    if key is None:
        return False, "its stats or slots left not read", None
    group = ((table.get("items") or {}).get(str(item_id)) or {}).get(key)
    if group is None:
        return False, "fewer than 3 identical sales", None
    p = price(group, seller, serial, now_ms)
    if p is None:
        return False, "fewer than 3 identical sales by other sellers", None
    if p["fair"] < MIN_FAIR:
        return False, f"fair {p['fair']:,.0f} under {MIN_FAIR:,}", p
    if price_each > p["bid"]:
        return False, f"over the S-curve bid {p['bid']:,.0f}" + (f" (no identical sale in {STALE_H} h: valued at the lowest of"
                                                                 f" the last {STALE_N}, {p['fair_used']:,.0f})" if p["stale"] else ""), p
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
    assert p["fair"] > 700_000 and p["stood"] == 150_000 and p["fair_used"] == 150_000 and p["bid"] < 150_000 * 0.3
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
    assert round(p["fair"]) == 1_299_999 and p["sell"] == 949_999 and p["fair_used"] == 949_999 and 340_000 < p["bid"] < 345_000
    p = price(dict(slain, a=[[300_000, "x", "07"]], w=[[300_000, "x", "07"]]), "Growths", "06")
    assert p["sell"] == p["fair"] and p["fair_used"] == 300_000     # (a bargain: caps what we pay, not what we sell at)
    many = dict(slain, s=slain["s"] * 2)                           # (10 sales: the fair alone to sell at)
    assert price(many, "Growths", "06")["sell"] == price(many, "Growths", "06")["fair"]
    # no identical sale (another seller's, another copy) in STALE_H: the bid on the lowest of the last STALE_N sales (the
    # oldest, 100,000, not among them); a table without times: no cap
    H_ = 3_600_000
    g = {"s": [[100_000, "a", "01", 10 * H_], [220_000, "b", "02", 20 * H_], [180_000, "c", "03", 30 * H_],
               [210_000, "d", "04", 40 * H_], [50_000, "x", "05", 60 * H_]], "a": []}
    key = key_of({"WATK": 7}, 0)
    tab = {"items": {"1": {key: g}}}
    st_ = {"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}}
    fresh, old = price(g, "x", None, 64 * H_), price(g, "x", None, 65 * H_)   # (x's own sale at 60 h left out: newest 40 h)
    assert fresh["newest"] == 40 * H_ and not fresh["stale"] and fresh["fair_used"] == fresh["fair"] > 190_000
    assert old["stale"] and old["fair_used"] == 180_000 and old["fair"] == fresh["fair"] and old["sell"] == fresh["sell"]
    each = (fresh["bid"] + old["bid"]) / 2
    assert decide(tab, 1, st_, each, "x", None, now_ms=64 * H_)[0]
    ok, why, p = decide(tab, 1, st_, each, "x", None, now_ms=65 * H_)
    assert not ok and "no identical sale in 24 h: valued at the lowest of the last 3, 180,000" in why and p is not None
    assert not price(g, "y", None, 65 * H_)["stale"]                         # (another seller: x's sale at 60 h counts)
    assert decide({"items": {"1": {key: {"s": [r[:3] for r in g["s"]], "a": []}}}}, 1, st_, each, "x", None, now_ms=10 ** 15)[0]
    # the owner's case: a +10 attack Work Gloves 9 days after its last sale, offered at 3M on a fair of 28.5M: still bought
    wg = {"s": [[33_000_000, "a", "01", 0], [28_499_999, "b", "02", 1], [26_499_999, "c", "03", 2], [26_400_000, "d", "04", 3],
                [29_999_999, "e", "05", 4]], "a": []}
    # the demand discount (owner, 2026-11-28): by the identical sales of the last 3 days, on the fair, the cheapest other
    # listing and the cheapest unsold copy alike; the 40k floor on the discounted fair; a table without times: none
    D_ = 24 * H_
    ts = {"s": [[100_000, "a", "01", 1 * D_], [100_000, "b", "02", 2 * D_], [100_000, "c", "03", 3 * D_]],
          "a": [[90_000, "r", "09"]], "w": [[80_000, "q", "08"]]}
    p0, p3 = price(ts, "x", None, now_ms=10 * D_), price(ts, "x", None, now_ms=3.5 * D_)
    assert p0["n3"] == 0 and abs(p0["demand"] - 0.86) < 1e-9 and round(p0["fair"]) == 86_000 and p0["raw"]["fair"] > 99_999
    assert p0["c1"] == 77_400 and round(p0["sell"]) == 77_400 and p0["stood"] == 68_800 and p0["raw"] == {
        "fair": p0["raw"]["fair"], "c1": 90_000, "stood": 80_000}
    assert p3["n3"] == 3 and abs(p3["demand"] - 0.93) < 1e-9 and round(p3["fair"]) == 93_000 and p3["c1"] == 83_700
    assert price({"s": [r[:3] for r in ts["s"]], "a": ts["a"]}, "x", None)["demand"] == 1.0
    low = {"s": [[66_000, "a", "01", 1 * D_], [66_000, "b", "02", 2 * D_], [66_000, "c", "03", 3 * D_]], "a": []}
    assert decide({"items": {"1": {key: low}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)[0]            # (61,380: over the floor)
    ok, why, _ = decide({"items": {"1": {key: low}}}, 1, st_, 5_000, "x", None, now_ms=10 * D_)      # (56,760: under it)
    assert not ok and "under 60,000" in why
    # the cap: never a bid over 0.80 x fair used, however high the S runs (owner, 2026-11-27)
    assert share(1e9) == CURVE["cap"] and share(40_000) < CURVE["cap"]
    assert decide({"items": {"1": {key: wg}}}, 1, st_, 3_000_000, "x", None, now_ms=216 * H_)[0]
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
