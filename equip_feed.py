"""An equipment copy's price (owner, 2026-11-21: "make sure that our actual buy triggers fully represent everything we see
in the deviations tab and equipment tab"), on the table the server's refresh writes (research/lean/sales_fair.py ->
equip_feed.json, served at /api/equip-feed). The same five steps as every item (pricing.py), per copy group:

  group   same item, same stats (the tooltip's) and same enhancement slots left
  n       of its group's last 20 sales, the other sellers', other copies' (BUY_MIN or more to buy it at all, IDENT_MIN or
          more for the whole bid: pricing.sales_share, OWNER_DECISIONS 302)
  fair    step 1: the lower, min(S, Q / premium), S the weighted median of the group's sales, Q its first-read quote
          median (pricing.fair; a table without the quote side: S); "blend" the blend of the two, THE fair (fair_formula:
          the Fair and Variants tabs). An ask over ASK_MAX x the sales median is no offer (owner, 2026-11-25: a Fish
          Spear at 100,000,000,000)
          The blend is also what our store lists the copy at to begin with (store.equip_fair; OWNER_DECISIONS 227).
          Smoothed since 2026-12-18 (OWNER_DECISIONS 290): the server's refresh writes the group's smoothed blend "bl"
          beside "bl0", the blend it was smoothed from; this copy's own blend moved as much (bl / bl0: the same when no
          seller or copy is left out), never under the lower
  sell    step 2, what a buy of it is judged on (an order's fair): pricing.list_fair on the table's credible low
          ("cl", the last 24 h) and the cheapest identical copy listed now, both over the bargain line
  chance  pricing.chance: N x fair / (N x fair + pricing.CHANCE_BAR), fair step 1's (the formula's, "fair_formula":
          OWNER_DECISIONS 226), N the group's sales N (each sale weighing 0.5 ^ (age in days / 1), the offering
          seller's and our own copies left out) as of its newest sale plus its quotes N as of its newest quote at a
          twentieth of a sale (the fair's weight, fair_formula.Q_SAY; owner, 2026-12-14: "N/N+a, where N = new sales N
          + Quotes N/20")
  bid     step 4: pricing.bid, the lower of 0.80 x sell x chance and what leaves 80,000 at our list price, times
          pricing.sales_share: 1/2 of it with 1 identical sale, 3/4 with 2 (OWNER_DECISIONS 308; 1/3 and 2/3 by 302)
  stood   the cheapest identical copy another seller listed in the last STOOD_D days that we haven't seen sold: shown on
          the Equipment tab, deciding nothing (the store's 3-hour price-down read it until OWNER_DECISIONS 227)

No S-curve since 2026-12-14 (owner: "again remove all S-curve"), and no cap at the cheapest identical copy for a group
under 10 sales (owner, 2026-12-14: "lets drop c5 number 2 the odd one out"; OWNER_DECISIONS 219): the credible low and
step 3's cut cover a cheaper copy.

Pure Python: the scraping PCs run it on every equipment offer."""
import json
import math
import os
import time

TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}   # (research/equip_scrolled/build.py)
import fair_formula as F
import pricing as P

K = "Equipment"
IDENT_MIN = P.KINDS[K]["sales"]   # the identical sales by other sellers a copy's group needs to be bought at its whole bid
#   (owner, 2026-12-14: "lets bring equipments back up to 3 identical sales minimum"; OWNER_DECISIONS 208); the refresh's
#   fair moves a sale to its item's normal copy by it too (research/lean/sales_fair.py)
BUY_MIN = P.KINDS[K]["least"]     # ... and to be bought at all: 1, at 1/3 or 2/3 of the bid under IDENT_MIN (owner, 2026-12-19:
#   "lets just implement the 1/3 2/3 discount but allowed buy trigger going forward for equipments variants";
#   pricing.sales_share, OWNER_DECISIONS 302). A copy we hold is priced from 1 too (price_held)
STOOD_D = 3                      # "stood": each copy's latest listing, read in this many days
ASK_MAX = 10                     # an ask over this many times the sales' weighted median: no offer
HALF_D = F.HALF_D               # a sale's weight halves every HALF_D days, the fair's (owner, 2026-12-14: "i want equipment
#                                 buy chance to use the 1 day as well"; 4 before)
CHANCE_BAR = P.CHANCE_BAR       # (pricing.chance's bar, mesos a day: the meta and the self-check read it here)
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


def value(sales, now_ms=None):
    """(value, N) of identical sales [(price, t ms or None)]: the weighted median, each sale weighing 0.5 ^ (its age in days
    / HALF_D) (one without its time: 1), N those weights summed; None for none."""
    if not sales:
        return None
    now = time.time() * 1000 if now_ms is None else now_ms
    w = [0.5 ** (max(0.0, now - t) / (HALF_D * 86_400_000)) if t is not None else 1.0 for _, t in sales]
    return wmedian([p for p, _ in sales], w), sum(w)


def serial_key(serial):
    """A copy's serial as every reading of it has it: its first 10 hex digits. The readings of 2026-11-15 to 11-18 hold
    '000000' and those 10 (the serial read 3 bytes early, until packet_shop's fix of 11-18; tools/repair_serials.py was
    never run on them): 86,534 of those are the first 10 of a later reading's serial, and no two of 764,644 full
    serials share theirs (2026-11-22). Until then a copy read in both forms was two copies: 1,027 sales counted the
    copy's own earlier sale as another copy's."""
    if not serial:
        return serial
    return serial[6:] if serial.startswith("000000") else serial[:10]


def price(group, seller, serial, now_ms=None, ours=(), min_n=BUY_MIN):
    """{n, na, fair, sell, c1, stood, fair_formula, cl, line0, line, bid, value, N, chance, chance_n, base,
    s_med, s_n, q_med, q_n, s_w, s_half, s_used} of a copy of this group offered by seller, or None under min_n sales by
    others. The table's group: {"s": [[price, seller, serial, t]] its sales in time order (t: ms), "a": [[price,
    seller, serial]] its live asks, "w": the same of the copies listed in the last STOOD_D days and not seen sold, each
    at its latest listing; "s0": its sales before those of "s", for the sales median alone (a group whose N asks for
    more than the last 20); "ns", "nt": its sales N and that N's time; "q", "nq", "nqt": its quote median, N and time;
    "cl": its credible low; a 5th field in a sale's row, 1: a giveaway (pricing.CHEAP_SALE), and "nl", "nlt" the N without them:
    out of the blend's sales side ("l_med", "l_n"), in everything we buy by; "bl", "bl0": its smoothed blend and the blend it was smoothed from (fair_formula.smooth);
    "sh": its sales median's H when not the formula's (fair_formula.SALES_HALF_FIXED, one group)}. ours: the serial keys of copies that are no sale, offer or unsold copy to price by
    (store.equip_fair: the ones we hold). now_ms: now (a test's). min_n: BUY_MIN to buy (decide; 1 since OWNER_DECISIONS
    302, 3 before); 1 for a copy we hold (owner, 2026-12-10: "3 identical sales yes that is to price buy trigger. but you
    shouldn't use that a filter to not sell an item").
    fair = sell: our list fair. line0: the bargain line on the formula's fair (an ask at or under it we would buy
    ourselves: not counted for the credible low or the cheapest copy). line: the same on our list fair. bid: the most we pay (pricing.bid, before a new item's cut):
    on sell, never over fair_formula (OWNER_DECISIONS 220). base: what the bid is on x chance."""
    skip = (set(ours) | {serial_key(serial)}) - {None}   # (the table's too, below: one made before 2026-11-22 holds whole serials)
    other = lambda s, c: s != seller and serial_key(c) not in skip   # noqa: E731
    used = [(p, t) for p, s, c, *t in group["s"] if other(s, c)]
    sales = [p for p, _ in used]
    n = len(sales)
    if n < max(1, min_n):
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
    s_half = group.get("sh") or F.half_n(n_new, F.SALES)   # ("sh": a one-off group's, fair_formula.SALES_HALF_FIXED)
    s_med = F.wmedian((older + [math.log10(p) for p in sales])[-F.keep(F.SALES):], s_half)
    s_used = min(len(older) + n, F.keep(F.SALES))   # (the sales the median read: the newest 60 since 2026-12-14, the
    #                                                  server's kept; the Variants tab shows them, owner 2026-12-12)
    q, nq = group.get("q"), F.n_at(group.get("nq") or 0.0, group.get("nqt"), now)
    lq = math.log10(q) if q else None
    # THE fair's own sales side (pricing.CHEAP_SALE, OWNER_DECISIONS 328): the same without the giveaways, the rows with a 5th
    # field (sales_fair.table_sales), and the group's N without them ("nl", "nlt")
    dear = lambda r: not (len(r) > 4 and r[4])   # noqa: E731
    l_med, nl, l_used = s_med, ns, s_used
    if not all(map(dear, group["s"])) or not all(map(dear, group.get("s0", ()))):
        some = [(r[0], r[3] if len(r) > 3 else None) for r in group["s"] if dear(r) and other(r[1], r[2])]
        lps = ([math.log10(r[0]) for r in group.get("s0", ()) if dear(r) and other(r[1], r[2])] + [math.log10(p) for p, _ in some])[-F.keep(F.SALES):]
        if lps:
            nl = (value(some, now) or (None, 0.0))[1]
            if group.get("nl") is not None:
                rest = value([(r[0], r[3] if len(r) > 3 else None) for r in group["s"] if dear(r)], now)
                nl += max(0.0, F.n_at(group["nl"], group["nlt"], now) - (rest[1] if rest else 0.0))
            l_t = group.get("nlt") or max((t for _, t in some if t), default=None)
            l_med = F.wmedian(lps, group.get("sh") or F.half_n(nl if l_t is None else nl * 2 ** (max(0.0, now - l_t) / F.HALF_MS), F.SALES))
            l_used = len(lps)
    fair_formula = round(10 ** P.fair(K, s_med, ns, lq, nq), 6)       # step 1 (round: 10 ** log10(4999) is not
    # 4999 to the last bit, and a copy offered exactly at the fair is not an offer over it)
    asks = [p for p, s, c in group["a"] if other(s, c) and math.log10(p) <= s_med + math.log10(ASK_MAX)]
    # The chance's N (owner, 2026-12-13 and 12-14): the sales N as of the newest sale plus the quotes N as of the newest
    # quote at the fair's weight (the table's own, not faded to now: flat between sales and quotes, so the bid doesn't
    # slide down every hour); pricing.chance
    n_chance = n_new + F.Q_SAY * (group.get("nq") or 0.0)
    chance = P.chance(n_new, group.get("nq") or 0.0, fair_formula)   # (on the formula's fair: OWNER_DECISIONS 226)
    # step 2 (pricing.list_fair): the table's credible low ("cl", the server's, over line0) and the cheapest identical
    # copy listed now that is no bargain. A copy at or under pricing.bargain (our buy level, 0.80 x list x chance) is
    # no offer to go by, and the line is on the list fair (owner, 2026-12-14; OWNER_DECISIONS 212; the bid
    # itself never over the formula's fair since 220, the line and so the list fair as before): the two are settled in
    # turns from the highest list fair down, never back up (a copy between the fair and the higher list fair's line made
    # the two take turns for ever: 4 of 27,699 groups on 12-14; the lower stands).
    line0 = P.bargain(K, fair_formula, chance)
    cl = float(group["cl"]) if group.get("cl") else None
    blend = round(max(10 ** P.blend(K, l_med, nl, lq, nq), fair_formula), 6)   # (rounded as the formula's fair is: with no quotes it is that fair)
    if group.get("bl") and group.get("bl0"):   # (the server's smoothing, OWNER_DECISIONS 290; never under the lower, as before)
        blend = round(max(blend * group["bl"] / group["bl0"], fair_formula), 6)
    line = sell = None
    for _ in range(len(asks) + 2):
        over = [a for a in asks if line is not None and a > line]
        turn = P.list_fair(K, fair_formula, blend, cl, math.inf if line is None else min(over) if over else None)
        sell = turn if sell is None else min(sell, turn)
        settled = P.bargain(K, sell, chance)
        if settled == line:
            break
        line = settled
    stood = [p for p, s, c in group.get("w", ()) if other(s, c)]
    return {"n": n, "na": len(asks), "fair": sell, "sell": sell, "c1": min(asks) if asks else None,
            "stood": min(stood) if stood else None,
            "fair_formula": fair_formula, "cl": cl, "line0": line0, "line": line, "bid": P.bid(K, sell, chance, fair=fair_formula),
            "value": v, "N": ns, "chance": chance, "chance_n": n_chance, "base": P.bid_on(sell, fair_formula) * chance,
            "blend": blend, "s_med": 10 ** s_med, "s_n": ns, "q_med": q, "q_n": nq, "s_w": F.weight(nl, nq) if q else 1.0,
            "s_half": s_half, "s_used": s_used, "l_med": 10 ** l_med, "l_n": nl, "l_used": l_used}


def price_held(item_groups, key, seller, serial, now_ms=None, ours=()):
    """price() of a copy we hold, to sell at its blend (store._equip_price; the Buyers tab's fair, buyers.copy_now): every
    tradable copy gets one (owner, 2026-12-10: "there should be no equipments or items that shouldn't be able to be
    priced unless its untradable ... the 3 limit is just to buy it"). Its own group's from 1 sale by another seller
    (IDENT_MIN is the buy trigger's alone); none (its stats and slots left never sold to another, or only to us): the
    nearest group of the item's (each stat's difference, slots left as a stat, over that stat's spread among the item's
    groups, summed), the lowest fair of the nearest, its "near" that group's key and its "sell" its fair (another
    stats' asks are no offer of this copy: no c1 or stood). None: no key or no group of the item priced.
    item_groups: the table's {copy key: group} of the item."""
    if not key or not item_groups:
        return None
    g = item_groups.get(key)
    p = price(g, seller, serial, now_ms, ours, min_n=1) if g else None
    if p is not None:
        return p
    own = json.loads(key)
    parsed = {k: json.loads(k) for k in item_groups if k != key}
    if not parsed:
        return None
    names = set(dict(own[0])) | {n for st, _ in parsed.values() for n, _ in st}
    spread = {}
    for n in names:
        v = [dict(st).get(n, 0) for st, _ in parsed.values()] + [dict(own[0]).get(n, 0)]
        spread[n] = (max(v) - min(v)) or 1
    lefts = [l for _, l in parsed.values()] + [own[1]]
    spread_l = (max(lefts) - min(lefts)) or 1
    mine = dict(own[0])

    def dist(st, left):
        d = dict(st)
        return sum(abs(d.get(n, 0) - mine.get(n, 0)) / spread[n] for n in names) + abs(left - own[1]) / spread_l

    best = None
    for k, (st, left) in sorted(parsed.items(), key=lambda kv: dist(*kv[1])):
        dk = dist(st, left)
        if best is not None and dk > best[0] + 1e-9:
            break
        q = price(item_groups[k], seller, serial, now_ms, ours, min_n=1)
        if q is not None and (best is None or q["fair"] < best[1]["fair"]):
            best = (dk, q, k)
    if best is None:   # (the nearest priced nothing, e.g. only our own copies' sales: the next ones)
        for k, (st, left) in sorted(parsed.items(), key=lambda kv: dist(*kv[1])):
            q = price(item_groups[k], seller, serial, now_ms, ours, min_n=1)
            if q is not None:
                best = (dist(st, left), q, k)
                break
    if best is None:
        return None
    q = dict(best[1])
    q.update(sell=q["fair"], c1=None, stood=None, near=best[2])
    return q


def decide(table, item_id, stats, price_each, seller, serial, now_ms=None, first_seen_ms=None, low=None):
    """(buy?, why, the price dict or None) for one equipment copy offered at price_each: THE BUY DECISION for a copy,
    the scraper's, the server's and the buyer's alike. first_seen_ms: the item's first sale if it is new (the feed
    row's; pricing.new_share). low: the lowest other offer of an identical copy in the last pricing.OFFERS_MIN minutes
    (the server's; step 3, pricing.cut); None: not known, the list fair. now_ms: now, for a test. The
    price dict carries "list" (the list price), "new" and "bid_now" (the bid: on the list price, never over
    "fair_formula", OWNER_DECISIONS 220). An excluded item
    (equip_excluded.json) never: no price dict either, as for a copy the table doesn't price (the buyer's NPC check
    still sees it: buyer.npc_offer)."""
    if int(item_id) in excluded():
        return False, f"too little traded ({_excluded[1]}: equip_excluded.json)", None
    key = copy_key(stats)
    if key is None:
        return False, "its stats or slots left not read", None
    return decide_key(table, item_id, key, price_each, seller, serial, now_ms, first_seen_ms, low)


def bid_now(p, first_seen_ms, low, now_ms):
    """Steps 3 and 4 on price()'s numbers p, in place: "list" and "step" (the cut under low, another seller's lower offer),
    "new" (a new item's share), "share" (pricing.sales_share of its n identical sales: 1/2, 3/4 or 1), "bid_full" (the bid
    at the whole share) and "bid_now", the most we pay for the copy now, the buy line aside (the Variants tab's buy level is
    worked out with it too: buy_level.copy_level). Returns p."""
    p["list"], p["step"] = P.cut(K, p["sell"], low)
    p["new"] = P.new_share(K, first_seen_ms, now_ms)
    p["bid_full"] = P.bid(K, p["list"], p["chance"], p["new"], fair=p["fair_formula"])   # (never over the formula's fair: 220)
    p["share"] = P.sales_share(K, p["n"])
    p["bid_now"] = p["bid_full"] * p["share"]   # (OWNER_DECISIONS 308: 1/2 or 3/4 of it with 1 or 2 identical sales)
    return p


def decide_key(table, item_id, key, price_each, seller, serial, now_ms=None, first_seen_ms=None, low=None):
    """decide() for a copy whose group key is known (the server's: an order's low_key)."""
    if int(item_id) in excluded():
        return False, f"too little traded ({_excluded[1]}: equip_excluded.json)", None
    group = ((table.get("items") or {}).get(str(item_id)) or {}).get(key)
    if group is None:
        return False, "no identical sale known", None
    p = price(group, seller, serial, now_ms)
    if p is None:
        return False, "no identical sale by other sellers", None
    bid_now(p, first_seen_ms, low, time.time() * 1000 if now_ms is None else now_ms)
    import trade_items
    if trade_items.held_key(item_id, key):   # (the owner's hold list: its share of the copy's blend alone, smoothed;
        #                                     pricing.held_bid, OWNER_DECISIONS 291)
        p["bid_now"] = P.held_bid(p["blend"], item_id)
        why = P.held_why(price_each, p["blend"], item_id)
        return (False, f"{why} ({p['n']} identical sales)", p) if why else (True, "the hold list's rule buys it", p)
    why = P.why_not(K, p["list"], price_each, p["chance"], p["new"], fair=p["fair_formula"])
    if p["share"] < 1 and price_each > p["bid_now"] and (not why or why.startswith("over the bid")):   # (OWNER_DECISIONS
        #  302: 1/3 or 2/3 of the whole bid with 1 or 2 identical sales; the whole one's own words when it can't leave the profit)
        why = share_why(p)
    if why:
        return False, f"{why} (sales + quotes N {p['chance_n']:.1f}, {p['n']} identical sales)", p
    return True, "the equipment rule buys it", p


def share_why(p):
    """Why a copy of fewer than IDENT_MIN identical sales is no buy over its share of the bid (OWNER_DECISIONS 302)."""
    n = p["n"]
    return (f"over {P.share_label(p['share'])} of the bid with {n} identical sale{'s' if n > 1 else ''}: {p['bid_now']:,.0f} "
            f"(the whole bid {p['bid_full']:,.0f} from {IDENT_MIN})")


def self_check():
    cap = P.KINDS[K]["cap"]
    assert copy_key({"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}, "Type": "Bow"}) == \
        key_of({"WATK": 7}, 0)
    assert wmedian([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0
    g = {"s": [[100, "a", "01"], [200, "b", "02"], [300, "c", "03"], [400, "x", "04"]], "a": []}
    assert price(g, "x", None)["n"] == 3 and price(g, "a", None) is not None   # (3 others' sales: IDENT_MIN 3)
    assert price(g, "a", "03")["n"] == 2 and price({"s": g["s"][:3], "a": []}, "a", "03")["n"] == 1   # (2 and 1 left: bought
    #  at 2/3 and 1/3 of the bid since OWNER_DECISIONS 302)
    assert price(g, "a", "03", min_n=IDENT_MIN) is None and price({"s": g["s"][:1], "a": []}, "a", None) is None   # (none left)
    # a copy we hold whose stats never sold: the nearest group's fair (each stat over its spread), the lower of a tie
    item = {key_of({"WATK": 60}, 5): {"s": [[15_000, "a", "11"], [15_000, "b", "12"]], "a": []},
            key_of({"WATK": 64}, 6): {"s": [[90_000, "a", "21"]], "a": [[70_000, "c", "22"]]},
            key_of({"WATK": 64}, 4): {"s": [[60_000, "a", "31"]], "a": []},
            key_of({"WATK": 64}, 7): {"s": [[80_000, "a", "41"], [80_000, "b", "42"], [80_000, "d", "43"]], "a": []}}
    held = price_held(item, key_of({"WATK": 64}, 5), None, "99")
    assert (held["near"], round(held["fair"]), held["sell"] == held["fair"], held["c1"]) == \
        (key_of({"WATK": 64}, 4), 60_000, True, None), held   # (64/4 and 64/6 both 1 away: the lower)
    assert price_held(item, key_of({"WATK": 60}, 5), None, "99").get("near") is None   # (its own group: from 2 sales)
    assert price_held({}, key_of({"WATK": 64}, 5), None, "99") is None and price_held(item, None, None, "99") is None
    assert price(g, "a", "03", min_n=1)["n"] == 2 and price({"s": g["s"][:1], "a": []}, "a", "01", min_n=1) is None   # (a
    #  copy we hold: from 1 other sale; none left: no price)
    # the bid: the lower of cap x sell x chance and what leaves the minimum profit (pricing.bid); the unsold copies of the
    # last days are "stood", never the bid's; the copy's own seller's and reading don't count
    g = {"s": [[750_000, "a", "01"], [750_000, "b", "02"], [650_000, "c", "03"]], "a": [],
         "w": [[199_999, "d", "04"], [150_000, "e", "05"]]}
    p = price(g, "x", None)
    # (a table without sale times: each sale weighs 1, N = 3, chance 3 x fair / (3 x fair + CHANCE_BAR))
    ch = lambda n, f: n * f / (n * f + CHANCE_BAR)   # noqa: E731  (pricing.chance on an N and the formula's fair)
    assert p["fair"] > 700_000 and p["stood"] == 150_000 and p["value"] == 750_000 and abs(p["chance"] - ch(3, p["fair_formula"])) < 1e-12
    assert abs(p["base"] - p["fair"] * ch(3, p["fair_formula"])) < 1e-6 and p["sell"] == p["fair"] and 0.88 < p["chance"] < 0.91   # (at the
    #  bar of 250,000 since OWNER_DECISIONS 308; 0.80 to 0.82 at 500,000, 293; 0.84 to 0.86 at 400,000)
    assert abs(p["bid"] - cap * p["base"]) < 1e-6 and p["bid"] == P.bid(K, p["sell"], p["chance"]) and p["line"] == cap * p["base"]
    assert price(g, "e", None)["stood"] == 199_999 and price(g, "x", "05")["stood"] == 199_999
    assert price({"s": g["s"], "a": []}, "x", None)["stood"] is None
    fish = {"s": [[10_999, f"s{k}", f"{k:02}"] for k in range(15)], "a": [[20_000, "a", "a1"], [100_000_000_000, "b", "b1"],
                                                                     [111_111_111_111, "c", "c1"]]}
    p = price(fish, "x", None)   # (the two parked asks are no offers)
    assert p["na"] == 1 and round(p["fair"]) == 10_999 and p["c1"] == 20_000 and p["bid"] == 0   # (10,999 can't bring 80,000)
    # a cheaper identical copy listed now no longer caps our list fair (owner, 2026-12-14; the Steel Slain of 2026-11-26:
    # five sales, fair 1,299,999, an identical copy listed at 949,999): the list fair stays the fair; step 3's cut
    # (pricing.cut) takes the copy up
    slain = {"s": [[1_299_999, "a", "01"], [999_999, "b", "02"], [2_149_999, "c", "03"], [1_300_000, "d", "04"], [299_999, "e", "05"]],
             "a": [[1_049_999, "SkyJ", "05"]], "w": [[1_049_999, "SkyJ", "05"]]}   # (949,999 that day: under our line now)
    p = price(slain, "Growths", "06")
    assert round(p["fair"]) == 1_299_999 and p["sell"] == p["fair"] and p["value"] == 1_299_999
    assert p["c1"] == 1_049_999 and p["stood"] == 1_049_999
    assert abs(p["base"] - p["sell"] * ch(5, p["fair_formula"])) < 1e-6 and abs(p["bid"] - cap * p["base"]) < 1e-6
    # an ask at or under our line is a bargain (we'd buy it ourselves): no price to go by
    q = price(dict(slain, a=[[300_000, "x", "07"]], w=[[300_000, "x", "07"]]), "Growths", "06")
    assert q["line"] > 300_000 and q["c1"] == 300_000 and q["stood"] == 300_000 and q["sell"] == p["sell"]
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
    assert p["value"] == 210_000 and abs(p["N"] - n6) < 1e-12 and abs(p["chance"] - ch(n6, p["fair_formula"])) < 1e-12
    assert abs(p["base"] - p["fair"] * ch(n6, p["fair_formula"])) < 1e-6 and round(p["sell"]) == 210_000
    assert abs(p["bid"] - P.bid(K, p["sell"], p["chance"], fair=p["fair_formula"])) < 1e-6
    # six days on with no sale: every weight down alike, the value the same; the chance stands at the newest sale's N
    # (owner, 2026-12-09: the bid flat between sales, not sliding down every hour)
    later = price(g, "x", None, now_ms=12 * D_)
    assert later["value"] == 210_000 and abs(later["N"] - n6 * 0.5 ** (6 / HALF_D)) < 1e-12
    assert abs(later["chance"] - p["chance"]) < 1e-12 and abs(later["bid"] - p["bid"]) < 1e-6
    assert decide(tab, 1, st_, p["bid"], "x", None, now_ms=6 * D_)[0] and decide(tab, 1, st_, p["bid"] - 1, "x", None, now_ms=12 * D_)[0]
    ok, why, q = decide(tab, 1, st_, p["bid"] + 1, "x", None, now_ms=12 * D_)
    assert not ok and "over the bid" in why and q is not None   # (the chance's line the lower here: 107,960 under 123,699)
    many = dict(g, ns=200.0, nt=6 * D_)   # (the same copy selling all day: the profit line the lower, 0.97 x 209,999 - 80,000)
    pm = price(many, "x", None, now_ms=6 * D_)
    assert pm["chance"] > 0.98 and abs(pm["bid"] - (0.97 * P.store_price(pm["sell"]) - 80_000)) < 1e-6
    assert "under the 80,000 a unit of Equipment needs" in decide({"items": {"1": {key: many}}}, 1, st_, pm["bid"] + 1, "x", None, now_ms=6 * D_)[1]
    assert q["list"] == q["sell"] and q["new"] == 1.0
    assert price({"s": [r[:3] for r in g["s"]], "a": []}, "x", None)["N"] == 4   # (no times: each sale 1)
    # the owner's case: a +10 attack Work Gloves 9 days after its last sale, offered at 3M on a fair of 28.5M: still bought;
    # the chance on the N as of its newest sale, 5
    wg = {"s": [[33_000_000, "a", "01", 0], [28_499_999, "b", "02", 1], [26_499_999, "c", "03", 2], [26_400_000, "d", "04", 3],
                [29_999_999, "e", "05", 4]], "a": []}
    p = price(wg, "x", None, now_ms=216 * H_)
    n9 = 5 * 0.5 ** (9 / HALF_D)
    assert p["value"] == 28_499_999 and abs(p["N"] - n9) < 1e-6 and abs(p["chance"] - ch(5, p["fair_formula"])) < 1e-6
    assert abs(p["bid"] - cap * p["sell"] * ch(5, p["fair_formula"])) < 1 and decide({"items": {"1": {key: wg}}}, 1, st_, 3_000_000, "x", None, now_ms=216 * H_)[0]
    ok, why, _ = decide({"items": {"1": {key: wg}}}, 1, st_, 23_000_000, "x", None, now_ms=216 * H_)
    assert not ok and why.startswith("over the bid") and f"chance {ch(5, p['fair_formula']):.2f}" in why
    # the cheapest other listing and the cheapest unsold copy as they are
    ts = {"s": [[100_000, "a", "01", 1 * D_], [100_000, "b", "02", 2 * D_], [100_000, "c", "03", 3 * D_]],
          "a": [[90_000, "r", "09"]], "w": [[80_000, "q", "08"]]}
    p0 = price(ts, "x", None, now_ms=10 * D_)
    assert round(p0["fair"]) == 100_000 and p0["c1"] == 90_000 and round(p0["sell"]) == 100_000 and p0["stood"] == 80_000
    # no fair floor (owner, 2026-12-13): the minimum profit alone keeps a cheap copy out
    low = {"s": [[110_000, "a", "01", 1 * D_], [110_000, "b", "02", 2 * D_], [110_000, "c", "03", 3 * D_]], "a": []}
    assert decide({"items": {"1": {key: low}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)[0]
    assert not decide({"items": {"1": {key: low}}}, 1, st_, 30_000, "x", None, now_ms=3.5 * D_)[0]   # (109,999 x 0.97 - 30,000 < 80,000)
    # never a bid over cap x our list fair x chance
    for grp in (g, slain, ts, wg):
        q = price(grp, "x", None, now_ms=216 * H_)
        assert q["bid"] <= cap * q["sell"] * q["chance"] + 1e-6 and q["base"] == q["sell"] * q["chance"]
    # the fair (every kind): the lower of the sales median and Q / premium; the blend beside it (THE fair, the tabs'),
    # w = Ns / (Ns + 0.05 Nq); a table without the quote side: the sales median
    fq = {"s": [[100_000, "a", "01", 0], [100_000, "b", "02", 0], [100_000, "c", "03", 0]], "a": [], "ns": 3.0, "nt": 0,
          "q": 220_000, "nq": 30.0, "nqt": 0}
    p, w, qp = price(fq, "x", None, now_ms=0), 3 / (3 + 0.05 * 30), 220_000 / F.PREMIUM["equipment"]
    assert abs(p["s_w"] - w) < 1e-12 and abs(p["fair"] - 100_000) < 1e-3 and p["q_med"] == 220_000
    assert abs(p["blend"] - 100_000 ** w * qp ** (1 - w)) < 1e-3
    # the chance's N: the sales N 3 plus the quotes N 30 at a twentieth of a sale (owner, 2026-12-14); a day on with no
    # sale or quote, both held at their newest point's value (the fair's weight, s_w, fades both to now as before)
    assert abs(p["chance"] - ch(4.5, p["fair_formula"])) < 1e-12 and abs(p["chance_n"] - 4.5) < 1e-12
    later = price(fq, "x", None, now_ms=86_400_000)
    assert abs(later["chance"] - p["chance"]) < 1e-12 and abs(later["q_n"] - 15) < 1e-12 and abs(later["s_n"] - 1.5) < 1e-12
    assert abs(price(dict(fq, q=99_000), "x", None, now_ms=0)["fair"] - 99_000 / F.PREMIUM["equipment"]) < 1e-3
    assert round(price({k: v for k, v in fq.items() if k not in ("q", "nq", "nqt")}, "x", None, now_ms=0)["fair"]) == 100_000
    # Ns: the group's sales older than the table's rows count (the table's N over its rows'), the ones left out don't;
    # the copies we hold (ours) are left out as the offering seller's are
    assert abs(price(dict(fq, ns=10.0), "x", None, now_ms=0)["s_n"] - 10) < 1e-9
    four = dict(fq, s=fq["s"] + [[900_000, "x", "04", 0]], ns=11.0)
    for q in (price(four, "x", None, now_ms=0), price(four, "y", None, now_ms=0, ours={"04"}), price(four, "y", "04", now_ms=0)):
        assert abs(q["s_n"] - 10) < 1e-9 and q["n"] == 3 and round(q["s_med"]) == 100_000
    assert price(four, "y", None, now_ms=0)["n"] == 4
    # a busy group (N 200: H 10): the table's rows before its last 20 ("s0") count for the sales median,
    # so 9 bargains among the last 20 don't halve it (Work Gloves, order 1834, 2026-12-07: 505k by 20 rows, 836k by 120);
    # the chance on the group's N, not the 20 rows'
    busy = {"s": [[800_000, "a", f"{i:02d}", 0] for i in range(11)] + [[250_000, "b", f"{i:02d}", 0] for i in range(11, 20)],
            "a": [], "ns": 200.0, "nt": 0}
    assert round(price(busy, "x", None, now_ms=0)["s_med"]) == 250_000
    busy["s0"] = [[800_000, "c", f"1{i:02d}", 0] for i in range(100)]
    p = price(busy, "x", None, now_ms=0)
    assert round(p["s_med"]) == 800_000 and p["n"] == 20 and abs(p["N"] - 200) < 1e-9 and abs(p["chance"] - ch(200, p["fair_formula"])) < 1e-12
    assert round(price(busy, "x", None, now_ms=8 * 86_400_000)["s_med"]) == 800_000   # (8 quiet days: the same median)
    # the one-off group (fair_formula.SALES_HALF_FIXED: "sh" 20): one sale in three a throwaway and the newest two of them,
    # as that glove's week: its median is a throwaway at the formula's H 2.5, a real sale at H 20, and the bid with it
    odd = {"s": [[2_000 if i % 3 == 2 or i > 17 else 1_000_000, "abc"[i % 3], f"{i:02d}", 0] for i in range(20)], "a": [], "ns": 20.0, "nt": 0}
    p, px = price(odd, "x", None, now_ms=0), price(dict(odd, sh=20.0), "x", None, now_ms=0)
    assert (p["s_half"], round(p["s_med"])) == (2.5, 2_000) and (px["s_half"], round(px["s_med"])) == (20.0, 1_000_000) and px["bid"] > 700_000 > p["bid"]
    # step 2. The credible low (owner, 2026-12-10): the table's "cl" under the formula's fair is our list fair, the bid
    # on it; over the formula's fair, nothing changes
    cg = {"s": [[2_500_000, k, f"{i:02d}", 0] for i, k in enumerate("abcde")], "a": [[1_000_000, "z", "90"], [2_005_000, "y", "91"]],
          "w": [[1_000_000, "z", "90"], [2_005_000, "y", "91"]], "ns": 5.0, "nt": 0}
    base = price(cg, "x", None, now_ms=0)
    p = price(dict(cg, cl=2_005_000), "x", None, now_ms=0)
    assert round(base["fair"]) == 2_500_000 and round(base["sell"]) == 2_500_000 and p["fair"] == 2_005_000 == p["sell"]
    assert p["fair_formula"] == base["fair"] and p["cl"] == 2_005_000 and abs(p["base"] - p["sell"] * p["chance"]) < 1e-6
    assert p["bid"] < base["bid"] and abs(base["line0"] - cap * 2_500_000 * base["chance"]) < 1e-3 and p["line0"] == base["line0"]
    lowcl = price(dict(cg, cl=900_000), "x", None, now_ms=0)   # (a credible low of 900,000: our list price, the bid under it)
    assert lowcl["sell"] == 900_000 and abs(lowcl["bid"] - cap * lowcl["base"]) < 1e-6
    assert price(dict(cg, cl=3_000_000), "x", None, now_ms=0)["fair"] == base["fair"]
    # the blend (owner, 2026-12-13): the credible low and the cheapest copy over our line both over the formula's fair (2.5M,
    # the sales side; the quotes' 3.3M / 1.09 = 3.03M): the list fair the blend, w = 5 / (5 + 0.05 x 50) = 2/3; the bid
    # still on the formula's fair, as with no credible low (owner, 2026-12-14; OWNER_DECISIONS 220)
    bq = dict(cg, q=3_300_000, nq=50.0, nqt=0, cl=3_200_000, a=[[1_000_000, "z", "90"], [3_250_000, "y", "91"]])
    pb = price(bq, "x", None, now_ms=0)
    assert round(pb["fair_formula"]) == 2_500_000 and round(pb["fair"]) == 2_664_746 == round(pb["blend"]) and pb["sell"] == pb["fair"]
    assert abs(pb["base"] - pb["fair_formula"] * pb["chance"]) < 1e-6 and pb["bid"] == price(dict(bq, cl=None), "x", None, now_ms=0)["bid"]
    assert abs(pb["bid"] - cap * 2_500_000 * pb["chance"]) < 1e-3 and pb["line"] > pb["bid"]   # (the line on the list fair, as before)
    assert round(price(dict(bq, cl=None), "x", None, now_ms=0)["fair"]) == 2_500_000   # (no credible low: the formula's)
    assert round(price(dict(bq, cl=2_600_000), "x", None, now_ms=0)["fair"]) == 2_600_000   # (the blend under the credible low)
    assert round(price(dict(bq, a=[[2_400_000, "y", "91"]]), "x", None, now_ms=0)["fair"]) == 2_500_000   # (a cheaper copy: no blend)
    assert p["c1"] == 1_000_000 and p["stood"] == 1_000_000   # (as read, the bargain too)
    # the decision at the list price the store would list at now (the server's: low, another seller's identical copy of
    # the last hour) and a new item's cut (first_seen_ms); an excluded item and a copy without a group never
    t5 = {"items": {"1": {key: cg}}}
    ok, _, q = decide(t5, 1, st_, 1_500_000, "x", None, now_ms=0)
    assert ok and q["list"] == q["sell"] and abs(q["bid_now"] - cap * 2_500_000 * q["chance"]) < 1e-3
    ok, why, q = decide(t5, 1, st_, 1_900_000, "x", None, now_ms=0, low=2_000_000)   # (the cut: 5% under, 2,375,000)
    assert not ok and round(q["list"]) == 2_375_000 and "over the bid" in why and round(q["bid_now"]) == round(cap * 2_375_000 * q["chance"])
    assert decide(t5, 1, st_, 1_400_000, "x", None, now_ms=0, low=2_000_000)[0]
    ok, why, q = decide(t5, 1, st_, 1_000_000, "x", None, now_ms=0, first_seen_ms=1)   # (a new item, 0 h: 62% off)
    assert not ok and abs(q["new"] - 0.38) < 1e-9 and "cut 62%" in why and decide(t5, 1, st_, 500_000, "x", None, now_ms=0, first_seen_ms=1)[0]
    assert decide_key(t5, 1, key, 1_500_000, "x", None, now_ms=0)[0] and decide_key(t5, 1, "nope", 1, "x", None)[2] is None
    assert decide(t5, 1, {"Weapon Attack": {"value": 7}}, 1, "x", None)[1] == "its stats or slots left not read"
    # the smoothed blend (OWNER_DECISIONS 290): the server's bl over bl0 moves this copy's blend as much, never under the
    # lower; the bid stays on the formula's fair whatever the blend
    ps = price(dict(bq, bl=2_600_000, bl0=pb["blend"]), "x", None, now_ms=0)
    assert round(ps["blend"]) == 2_600_000 and ps["bid"] == pb["bid"] and ps["fair_formula"] == pb["fair_formula"]
    assert round(price(dict(bq, bl=2_000_000, bl0=pb["blend"]), "x", None, now_ms=0)["blend"]) == 2_500_000
    # the blend's copy (bq): its list fair 2,664,746, bid on the formula's 2,500,000 (OWNER_DECISIONS 220)
    tb, b0 = {"items": {"1": {key: bq}}}, cap * 2_500_000 * pb["chance"]
    ok, _, q = decide(tb, 1, st_, math.floor(b0), "x", None, now_ms=0)
    assert ok and round(q["list"]) == 2_664_746 and abs(q["bid_now"] - b0) < 1e-3
    ok, why, q = decide(tb, 1, st_, math.floor(b0) + 1, "x", None, now_ms=0)
    assert not ok and "x fair 2,500,000" in why
    # 1 or 2 identical sales by other sellers: 1/2 or 3/4 of the whole bid (OWNER_DECISIONS 308; 1/3 or 2/3 by 302); none: never
    one, two = {"s": [[900_000, "a", "01"]], "a": []}, {"s": [[900_000, "a", "01"], [900_000, "b", "02"]], "a": []}
    full = decide({"items": {"1": {key: dict(two, s=two["s"] + [[900_000, "c", "03"]])}}}, 1, st_, 1, "x", None, now_ms=0)[2]
    for grp, n in ((one, 1), (two, 2)):
        ok, _, q = decide({"items": {"1": {key: grp}}}, 1, st_, 1, "x", None, now_ms=0)
        sh = P.sales_share(K, n)
        assert ok and q["n"] == n and q["share"] == sh == (0.5, 0.75)[n - 1] and abs(q["bid_now"] - q["bid_full"] * sh) < 1e-6 and q["bid_full"] > 0
        tab = {"items": {"1": {key: grp}}}
        assert decide(tab, 1, st_, math.floor(q["bid_now"]), "x", None, now_ms=0)[0]
        ok, why, _ = decide(tab, 1, st_, math.floor(q["bid_now"]) + 1, "x", None, now_ms=0)
        assert not ok and why.startswith(f"over {P.share_label(sh)} of the bid with {n} identical sale") and f"{q['bid_now']:,.0f}" in why
        ok, why, _ = decide(tab, 1, st_, math.floor(q["bid_full"]) + 1, "x", None, now_ms=0)   # (over the whole one too)
        assert not ok and why.startswith(f"over {P.share_label(sh)} of the bid")
    assert full["share"] == 1.0 and full["bid_now"] == full["bid_full"]
    assert decide({"items": {"1": {key: one}}}, 1, st_, 1, "a", "01", now_ms=0)[1] == "no identical sale by other sellers"
    assert decide({"items": {}}, 1, st_, 1, "x", None)[1] == "no identical sale known"
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
