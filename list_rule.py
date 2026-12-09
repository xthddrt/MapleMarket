"""Our stores' list price above fair: toward the lowest other offer of the last 30 minutes, for what is worth 300k or
more (owner, 2026-12-08: "list it at the higher of fair OR average of fair and lowest current offer", "only if lowest
current offer is above fair"; 2026-12-09: "ok i like the 25% cap", "lets use plain 30min, and i want this to be built
for all items including equipments"; the steps as the owner confirmed them that day: under 300k "Stay at fair", 1M or
more "At the lowest offer", Steely "One rule for all"; later that day, of 1M or more: "Yes, 2% under").

  fair          what the store lists at today: an item's fair in the pricing feed; an equipment copy's own price
                (store.equip_fair: its fair by its stats, after the two rules that price a copy down)
  lowest offer  the cheapest unsold offer of the same item (equipment: an identical copy, same stats and slots left)
                from another seller read in the last 30 minutes, our own stores and what we ordered left out: the
                server's low_offers.Store, asked once per store set-up (POST /api/lows; store.list_lows)

  fair under 300k        fair, as before
  fair 300k to 1M        halfway between fair and the lowest offer, when that offer is above fair
  fair 1M or more        2% under the lowest offer, when that is above fair (UNDER: exactly at an offer, or the one
                         meso under it the rounding gives, sells like a tie; an offer under 2% over fair: fair)
  never over fair + 25%, never under fair; no offer read in the 30 minutes, or no answer from the server: fair
  an equipment copy      never over its ceiling (the cheapest identical copy another seller lists now, by the
                         equipment table, that we would not buy ourselves: a bargain is no ceiling; owner, 2026-12-09;
                         worth 1M or more: never over 2% under that copy either, owner that day: "yes everything
                         1mil + if being sold at lowest offer in 30min which is higher than fair gets 2% discount"),
                         and not raised at all while one of its price-down rules holds it
                         (listed 6 hours unsold, or priced down to an identical copy: store.equip_limits)
then the store's rounding (buy_rule.store_price: 3 leading digits, then 9s, down), which the caller passes in.

MODE: "off" the stores ask nothing and list as before; "log" they ask and list as before, and every set-up records
what the rule would have listed (logs/list_rule.jsonl); "on" they list at the rule's price. Built "log" (owner,
2026-12-09, of the buy line it shares its numbers with: "build it now and we'll turn it on when it looks good").
ON_ALREADY: what was listed at the higher of fair and the lowest offer before this rule existed (Steely; owner,
2026-12-08, OWNER_DECISIONS 110) gets the rule's price in "log" too, so building this in "log" takes nothing back:
when its hold (111) is lifted it lists as 110 decided, by this rule's numbers. "off" switches that off as well.

Why these steps (30 days of the server's scans to 2026-12-08, 6.66M listings of 879 non-equipment items): every % over
fair slows a sale and there is no safe band (5.1 hours a sale at fair, 7.7 at +2%, 12.6 at +7%, 16.7 at +10%), and
being above the lowest other offer costs far more on a dear item (5% above it: 0.82 x the selling rate under 100k,
0.42 x at 300k-1M, 0.34 x at 1M or more); a mark-up on everything loses (fair +2%: -1.0M to -3.8M a day), the steps on
300k and up gain a little (+0.03M to +0.06M a day on what we listed 12-03 to 12-08). Equipment was not in that test.

Standard library only: no game, no network, no clock.

    python list_rule.py      its self-check
"""
MODE = "log"
ON_ALREADY = {2070005}   # Steely Throwing Knives: the rule's price whenever MODE is not "off" (see above)
WINDOW = "30"            # which of the server's two numbers ("30", "60": minutes) the price follows
STEP_FROM = 300_000      # fair from which a price may go above fair
FULL_FROM = 1_000_000    # fair from which it goes all the way to UNDER x the lowest offer
UNDER = 0.98             # (owner, 2026-12-09: "Yes, 2% under". 3.87M first-read listings, 11-15 to 12-08, that offer 5%+
#                          over fair, selling rate against the item's average listing: 1-3% under it 1.96 (300k-1M) and
#                          2.22 (1M+); under it by less than 0.1% 1.06 and 0.49; the same price 1.07 and 0.66:
#                          research/list_above_fair/sim.txt)
HALF = 0.5               # under FULL_FROM: this share of the way from fair to the lowest offer
CAP = 1.25               # never over this x fair


def target(fair, low, ceiling=None):
    """(the price before rounding, the step taken in words) for something of this fair whose lowest other offer of the
    last 30 minutes is low (None: none read). ceiling: a price it may not pass (an equipment copy's cheapest identical
    offer; from FULL_FROM it stays UNDER x that copy too, never level with it; one that leaves no room above fair:
    fair)."""
    if not fair or fair <= 0:
        return fair, "no fair"
    if fair < STEP_FROM:
        return fair, "fair: under 300k"
    if not low:
        return fair, "fair: no other offer read in the 30 minutes"
    if low <= fair:
        return fair, "fair: the lowest other offer is not above it"
    if fair >= FULL_FROM:
        t, step = UNDER * low, "2% under the lowest other offer"
        if t <= fair:
            return fair, "fair: the lowest other offer is under 2% above it"
    else:
        t, step = fair + HALF * (low - fair), "halfway to the lowest other offer"
    if t > CAP * fair:
        t, step = CAP * fair, step + ", capped at fair +25%"
    if ceiling is not None:
        full = fair >= FULL_FROM
        top = UNDER * ceiling if full else ceiling
        if t > top:
            if top <= fair:
                return fair, "fair: an identical copy is listed " + ("at or under it" if ceiling <= fair else "under 2% above it")
            t, step = top, step + (", held to 2% under the cheapest identical copy listed" if full else ", held to the cheapest identical copy listed")
    return t, step


def quote(fair, lows, round_price, ceiling=None, hold=None):
    """What the rule says for one listing: {"at_fair": the price as before, "rule": the rule's price (never under
    at_fair), "step": why, "low": the lowest other offer it used or None, "lows": the server's numbers as they
    came, "ceiling": as given}. lows: the server's answer for this key ({"30": [price each, offers read] or None, "60":
    ...}; an offer read by two passes in the window counts twice) or None (no answer). round_price: fair -> the store's price (store.sell_price). hold: why this listing
    may not be raised at all (an equipment copy held down by one of its own rules), or None."""
    low = (lows or {}).get(WINDOW)
    low = low[0] if low else None
    t, step = (fair, f"fair: {hold}") if hold else target(fair, low, ceiling)
    at_fair = round_price(fair)
    return {"at_fair": at_fair, "rule": max(at_fair, round_price(t)), "step": step, "low": low, "lows": lows or None,
            "ceiling": ceiling}


def listed(q, at_fair, item_id=None):
    """The price a store lists at: the rule's when there is a quote and MODE is "on" (or "log" for an item of
    ON_ALREADY), else the price as before."""
    return q["rule"] if q and (MODE == "on" or (MODE == "log" and item_id in ON_ALREADY)) else at_fair


def could_be(fair, price, round_price):
    """True when a store row at this price can be our listing of something of this fair: the price as before, or (MODE
    "on", fair from 300k) one the rule can have given, up to the cap. For telling items of one cut-short name apart."""
    at_fair = round_price(fair)
    if price == at_fair:
        return True
    return MODE == "on" and fair >= STEP_FROM and at_fair < price <= round_price(CAP * fair)


def record(listings, answer, now_s):
    """One set-up's line for logs/list_rule.jsonl: when, the mode, the server's time and the shop reads behind its 30
    minutes (None: it did not answer), and for each listing its key, fair, the server's numbers, the price as before, the
    rule's price and step, and the price listed. listings: store.plan's (each with "rule": quote's answer, or None)."""
    rows = []
    for e in listings:
        q = e.get("rule") or {}
        rows.append({"item_id": e["item_id"], "name": e["name"], "kind": e["kind"], "key": e.get("low_key"),
                     "count": e["count"], "fair": round(e["fair"]), "price": e["price"], "at_fair": q.get("at_fair"),
                     "rule": q.get("rule"), "step": q.get("step"), "lows": q.get("lows"), "ceiling": q.get("ceiling")})
    return {"at": round(now_s, 3), "mode": MODE, "window": WINDOW, "server_at": (answer or {}).get("at"),
            "scans_30": (answer or {}).get("scans_30"), "answered": answer is not None, "rows": rows}


if __name__ == "__main__":
    r = lambda f: int(f)   # noqa: E731  (no rounding: the steps alone)
    assert target(299_999, 400_000) == (299_999, "fair: under 300k")
    assert target(300_000, 360_000) == (330_000.0, "halfway to the lowest other offer")
    assert target(999_999, 1_100_000)[0] == 999_999 + 0.5 * (1_100_000 - 999_999)
    assert target(1_000_000, 1_100_000) == (UNDER * 1_100_000, "2% under the lowest other offer")
    assert target(1_000_000, 1_015_000) == (1_000_000, "fair: the lowest other offer is under 2% above it")
    assert target(1_000_000, 2_000_000) == (1_250_000.0, "2% under the lowest other offer, capped at fair +25%")
    assert target(500_000, 400_000)[0] == 500_000 and target(500_000, None)[0] == 500_000
    assert target(1_000_000, 1_200_000, ceiling=1_100_000)[0] == UNDER * 1_100_000
    assert target(1_000_000, 1_200_000, ceiling=1_015_000) == (1_000_000, "fair: an identical copy is listed under 2% above it")
    assert target(600_000, 800_000, ceiling=650_000) == (650_000, "halfway to the lowest other offer, held to the cheapest identical copy listed")
    assert target(1_000_000, 1_200_000, ceiling=900_000)[0] == 1_000_000
    assert quote(1_000_000, {"30": [1_100_000, 2]}, r)["rule"] == 1_078_000
    assert quote(1_000_000, {"30": [1_100_000, 2]}, r, hold="stood unsold")["rule"] == 1_000_000
    assert quote(1_000_000, None, r)["rule"] == 1_000_000
    q = quote(15_000_000, {"30": [16_000_000, 2]}, r)
    assert MODE == "log" and listed(q, q["at_fair"]) == 15_000_000 and listed(q, q["at_fair"], 2070005) == 15_680_000
    print("ok")
