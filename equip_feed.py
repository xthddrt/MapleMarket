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
  fair used = under 10 identical sales: no higher than the cheapest identical copy another seller lists, else fair;
         and never above the cheapest identical copy another seller listed 6 h to 3 days ago that hasn't sold since
         (the buy limit only: the fair, the orders' fair and our store's price stay; owner, 2026-11-25, after a Vaulter
         2000 at 750,000 from three week-old sales while eight copies stood unsold down to 199,999; backtest of 15 days:
         no losing buy, was 10 for -3.0M, net +10.15M, was +9.17M)
  buy  = n >= 3, fair >= 40,000 and price <= (0.25 + 0.50 / (1 + (1,097,637 / fair used)^1.90)) x fair used

Pure Python: the scraping PCs run it on every equipment offer."""
import json
import math

TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}   # (research/equip_scrolled/build.py)
IDENT_MIN, IDENT_HL, MIN_ASKS, ASK_Q = 3, 5, 3, 10    # (model.py IDENT_MIN / IDENT_HL / MIN_ASKS; ask_comp's 10th)
MIN_FAIR, CONS_N = 40_000, 10                         # (the tab's MIN_FAIR and CONS_N)
STOOD_H, STOOD_D = 6, 3                               # the buy cap's asks: first read this many hours to days before
ASK_MAX = 10                                          # an ask over this many times the sales' weighted median: no offer
CURVE = {"lo": 0.25, "hi": 0.75, "mid": 1_097_637, "g": 1.90}   # (the tab's FITTED, owner 2026-11-21)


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
    return CURVE["lo"] + (CURVE["hi"] - CURVE["lo"]) / (1 + (CURVE["mid"] / fair) ** CURVE["g"])


def serial_key(serial):
    """A copy's serial as every reading of it has it: its first 10 hex digits. The readings of 2026-11-15 to 11-18 hold
    '000000' and those 10 (the serial read 3 bytes early, until packet_shop's fix of 11-18; tools/repair_serials.py was
    never run on them): 86,534 of those are the first 10 of a later reading's serial, and no two of 764,644 full
    serials share theirs (2026-11-22). Until then a copy read in both forms was two copies: 1,027 sales counted the
    copy's own earlier sale as another copy's."""
    if not serial:
        return serial
    return serial[6:] if serial.startswith("000000") else serial[:10]


def price(group, seller, serial):
    """{n, na, fair, c1, stood, fair_used, bid} of a copy of this group (the table's {"s": [[price, seller, serial]] its
    sales in time order, "a": [[price, seller, serial]] its live asks, "w": the same of the asks that stood, STOOD_H to
    STOOD_D old and unsold}) offered by seller, or None under IDENT_MIN sales."""
    serial = serial_key(serial)   # (the table's too, below: one made before 2026-11-22 holds whole serials)
    sales = [p for p, s, c in group["s"] if s != seller and (serial is None or serial_key(c) != serial)]
    n = len(sales)
    if n < IDENT_MIN:
        return None
    y = [math.log10(p) for p in sales]
    s5 = wmedian(y, [0.5 ** ((n - 1 - k) / IDENT_HL) for k in range(n)])
    asks = [math.log10(p) for p, s, c in group["a"] if s != seller and (serial is None or serial_key(c) != serial)]
    asks = [a for a in asks if a <= s5 + math.log10(ASK_MAX)]
    fair = 0.5 * s5 + 0.5 * percentile(asks, ASK_Q) if len(asks) >= MIN_ASKS else s5
    fair = 10 ** fair
    c1 = round(10 ** min(asks)) if asks else None
    fu = min(fair, c1) if c1 is not None and n < CONS_N else fair
    stood = [p for p, s, c in group.get("w", ()) if s != seller and (serial is None or serial_key(c) != serial)]
    stood = min(stood) if stood else None
    fu = min(fu, stood) if stood is not None else fu
    return {"n": n, "na": len(asks), "fair": fair, "c1": c1, "stood": stood, "fair_used": fu, "bid": share(fu) * fu}


def decide(table, item_id, stats, price_each, seller, serial):
    """(buy?, why, the price dict or None) for one equipment copy offered at price_each."""
    key = copy_key(stats)
    if key is None:
        return False, "its stats or slots left not read", None
    group = ((table.get("items") or {}).get(str(item_id)) or {}).get(key)
    if group is None:
        return False, "fewer than 3 identical sales", None
    p = price(group, seller, serial)
    if p is None:
        return False, "fewer than 3 identical sales by other sellers", None
    if p["fair"] < MIN_FAIR:
        return False, f"fair {p['fair']:,.0f} under {MIN_FAIR:,}", p
    if price_each > p["bid"]:
        return False, f"over the S-curve bid {p['bid']:,.0f}", p
    return True, "the Equipment tab's rule buys it", p


def self_check():
    assert copy_key({"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}, "Type": "Bow"}) == \
        key_of({"WATK": 7}, 0)
    assert wmedian([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0 and percentile([1.0, 2.0, 3.0, 4.0], 10) == 1.3
    g = {"s": [[100, "a", "01"], [200, "b", "02"], [300, "c", "03"], [400, "x", "04"]], "a": []}
    assert price(g, "x", None)["n"] == 3 and price(g, "a", None) is not None and price(g, "a", "03") is None
    # the stood asks cap the buy limit, never the fair; the copy's own seller's and its own reading don't count
    g = {"s": [[750_000, "a", "01"], [750_000, "b", "02"], [650_000, "c", "03"]], "a": [],
         "w": [[199_999, "d", "04"], [150_000, "e", "05"]]}
    p = price(g, "x", None)
    assert p["fair"] > 700_000 and p["stood"] == 150_000 and p["fair_used"] == 150_000 and p["bid"] < 150_000 * 0.3
    assert price(g, "e", None)["stood"] == 199_999 and price(g, "x", "05")["stood"] == 199_999
    assert price({"s": g["s"], "a": []}, "x", None)["stood"] is None
    fish = {"s": [[10_999, f"s{k}", f"{k:02}"] for k in range(15)], "a": [[20_000, "a", "a1"], [100_000_000_000, "b", "b1"],
                                                                     [111_111_111_111, "c", "c1"]]}
    p = price(fish, "x", None)   # (the two parked asks left out: under 3 asks, the sales alone)
    assert p["na"] == 1 and round(p["fair"]) == 10_999 and p["c1"] == 20_000   # (a table without "w": as before)
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
