"""Our stores' list price: fair, or 2.5% to 5% under fair when another seller offers it for less (owner, 2026-12-09,
late: "in terms of selling listing price adjustment, lets just do this. you list at fair. so no more list above fair to
the lowest offer thing. just sell at fair. OR if there is offer in the last 30min less than fair, sell at fair * .975";
OWNER_DECISIONS 118, in place of 113's steps above fair; 2026-12-10: "use 2.5% discount if there was a lowest offer 30min
ago was lower. and up to 5% discount if the lowest was 5% lower than fair or more", OWNER_DECISIONS 135).
  fair          what the store lists at: an item's fair in the pricing feed; an equipment copy's own price
                (store.equip_fair: its fair by its stats, after its two price-down rules)
  lowest offer  the cheapest unsold offer of the same item (equipment: an identical copy, same stats and slots left)
                from another seller read in the last 30 minutes, our own stores and what we ordered left out: the
                server's low_offers.Store, asked once per store set-up (POST /api/lows; store.list_lows)
  an offer under fair, but not 2.5% under      UNDER_FAIR x fair (2.5% under)
  an offer 2.5% to 5% under fair               at that offer
  an offer 5% or more under fair               MOST_UNDER x fair (5% under, never lower)
  otherwise             fair (no offer read in the 30 minutes, none under fair, or no answer from the server)
  NX                    always fair, whatever another seller offers (owner, 2026-12-11: "ok for nx lets remove that 2.5%
                        discount thing if there is a lower offer"; OWNER_DECISIONS 195): the store passes nx=True for an
                        NX piece (the game's cash items and NX_LIKE's coupon; stars and bullets are no NX and keep the rule)
then the store's rounding (buy_rule.store_price: 3 leading digits, then 9s, down), which the caller passes in.
MODE: "off" the stores ask nothing and list at fair; "log" they ask, list at fair, and every set-up records what the
rule would have listed (logs/list_rule.jsonl); "on" they list at the rule's price (and record it). "on" since the
owner's words above.
Standard library only: no game, no network, no clock.

    python list_rule.py      its self-check
"""
MODE = "on"
WINDOW = "30"            # which of the server's two numbers ("30", "60": minutes) the price follows
UNDER_FAIR = 0.975       # the least cut under an offer below fair (owner, 2026-12-09: "sell at fair * .975")
MOST_UNDER = 0.95        # the most (owner, 2026-12-10: "up to 5% discount if the lowest was 5% lower than fair or more")


def target(fair, low, nx=False):
    """(the price before rounding, the step taken in words) for something of this fair whose lowest other offer of the
    last 30 minutes is low (None: none read). nx: an NX piece, always at fair (OWNER_DECISIONS 195)."""
    if not fair or fair <= 0:
        return fair, "no fair"
    if nx:
        return fair, "fair: NX lists at fair, whatever another seller offers"
    if not low:
        return fair, "fair: no other offer read in the 30 minutes"
    if low < fair:
        if low >= UNDER_FAIR * fair:
            return UNDER_FAIR * fair, "2.5% under fair: another seller's offer under fair in the 30 minutes"
        if low <= MOST_UNDER * fair:
            return MOST_UNDER * fair, "5% under fair: another seller's offer 5% or more under fair in the 30 minutes"
        return low, f"{100 * (1 - low / fair):.1f}% under fair: at another seller's offer in the 30 minutes"
    return fair, "fair: no other offer under it"


def quote(fair, lows, round_price, nx=False):
    """What the rule says for one listing: {"at_fair": the price at fair, "rule": the rule's price, "step": why, "low":
    the lowest other offer it used or None, "lows": the server's numbers as they came}. lows: the server's answer for
    this key ({"30": [price each, offers read] or None, "60": ...}) or None (no answer). round_price: fair -> the
    store's price (store.sell_price). nx: an NX piece (target's)."""
    low = (lows or {}).get(WINDOW)
    low = low[0] if low else None
    t, step = target(fair, low, nx)
    return {"at_fair": round_price(fair), "rule": round_price(t), "step": step, "low": low, "lows": lows or None}


def listed(q, at_fair):
    """The price a store lists at: the rule's when there is a quote and MODE is "on", else the price at fair."""
    return q["rule"] if q and MODE == "on" else at_fair


def could_be(fair, price, round_price):
    """True when a store row at this price can be our listing of something of this fair: the price at fair, or (MODE
    "on") 2.5% to 5% under it. For telling items of one cut-short name apart."""
    return price == round_price(fair) or (MODE == "on"
                                          and round_price(MOST_UNDER * fair) <= price <= round_price(UNDER_FAIR * fair))


def record(listings, answer, now_s):
    """One set-up's line for logs/list_rule.jsonl: when, the mode, the server's time and the shop reads behind its 30
    minutes (None: it did not answer), and for each listing its key, fair, the server's numbers, the price at fair, the
    rule's price and step, and the price listed. listings: store.plan's (each with "rule": quote's answer, or None)."""
    rows = []
    for e in listings:
        q = e.get("rule") or {}
        rows.append({"item_id": e["item_id"], "name": e["name"], "kind": e["kind"], "key": e.get("low_key"),
                     "count": e["count"], "fair": round(e["fair"]), "price": e["price"], "at_fair": q.get("at_fair"),
                     "rule": q.get("rule"), "step": q.get("step"), "lows": q.get("lows")})
    return {"at": round(now_s, 3), "mode": MODE, "window": WINDOW, "server_at": (answer or {}).get("at"),
            "scans_30": (answer or {}).get("scans_30"), "answered": answer is not None, "rows": rows}


if __name__ == "__main__":
    r = lambda f: int(f)   # noqa: E731  (no rounding: the steps alone)
    assert target(1_000_000, 999_999) == (975_000.0, "2.5% under fair: another seller's offer under fair in the 30 minutes")
    assert target(1_000_000, 1_000_000) == (1_000_000, "fair: no other offer under it")
    assert target(1_000_000, 5_000_000)[0] == 1_000_000 and target(40_000, None)[0] == 40_000
    assert target(1_000_000, 960_000)[0] == 960_000 and target(1_000_000, 950_000)[0] == 950_000
    assert target(1_000_000, 1)[0] == 950_000 and target(1_000_000, 975_000)[0] == 975_000
    assert quote(1_000_000, {"30": [900_000, 2], "60": [800_000, 3]}, r)["rule"] == 950_000
    assert quote(1_000_000, {"30": None, "60": [800_000, 3]}, r)["rule"] == 1_000_000   # (the 60-minute number is not used)
    assert target(85_524, 65_000, nx=True)[0] == 85_524 and quote(85_524, {"30": [84_999, 10]}, r, nx=True)["rule"] == 85_524
    assert quote(1_000_000, None, r)["rule"] == 1_000_000
    print("ok")
