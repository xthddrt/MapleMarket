"""The equipment buy rule for the live buyer (owner, 2026-11-21: "make sure that our actual buy triggers fully represent
everything we see in the deviations tab and equipment tab"), on the table the server's refresh writes
(research/lean/sales_fair.py -> equip_feed.json, served at /api/equip-feed):

  group  a copy's group: same item, same stats (the tooltip's) and same enhancement slots left
  n      of its group's last 20 sales, the other sellers', other copies' (IDENT_MIN or more to price it)
  fair   fair_formula.fair_min (owner, 2026-12-10 ~17:00, OWNER_DECISIONS 164: every kind but NX): min(S, Q / 1.10), S the
         weighted median of the group's sales, Ns its sales N (4-day half-life), Q its first-read quote median. A table
         without the quote side: S. Then the lower of it and the table's credible low ("cl"). An ask over ASK_MAX x the
         sales median is no offer to match or undercut (owner, 2026-11-25: a Fish Spear at 100,000,000,000)
  sell   our list fair (our store's price, an order's fair): under CONS_N identical sales the lower of fair and the
         cheapest identical copy another seller lists now that we wouldn't buy ourselves (owner, 2026-11-26); else fair
  stood  the cheapest identical copy another seller listed in the last STOOD_D days that we haven't seen sold (owner,
         2026-11-26: "we should definately factor in offers. unsold and current")

THE BUY RULE (owner, 2026-11-28: "the 0.8 cap is suppose to be for what final listed price/buy price minimum discount
is"; "i like how in the scrolls and nx situation it all can be shown in 1 graph"):
  chance = N / (N + CHANCE_A), N the fair's sales N, Ns (each sale weighing 0.5 ^ (age in days / 4), the offering
           seller's and our own copies left out) plus its quotes N, Nq (each first-read quote the same), each as of
           its own newest sale / quote, flat in between (owner, 2026-12-13: "if we are doing that for sales we should do
           that for quotes as well"; the sales N's since 2026-12-09, the two medians' windows the same): even odds at one (owner, 2026-12-13: "Sales N + quotes N, N/(N+1). implement this as the new buy trigger
           equipment chance filter", after scoring it on their marks of 2,379 no-chance buys: 72% of the wanted, 49% of
           the rest, 17 of the 19 wanted 1M+; research/equip_nochance_review). Was the sales N alone over N + 2 (owner,
           2026-11-28: "i again want to avoid all the bad sales like SAI or Serpant's tongue")
  base   = sell x chance: what our store would list it at now, times the chance it sells (owner, 2026-12-14: "the bid
           is always a direct reflection of what the immediate listing sell price is"; OWNER_DECISIONS 212; sell and
           the bid settled together, price)
  buy    = n >= IDENT_MIN, sell >= MIN_FAIR, price <= min(0.75, S(base)) x base, S the CURVE below; and the copy brings
           buy_rule.MIN_PROFIT_TOP at our list (the buyer's check)

Pure Python: the scraping PCs run it on every equipment offer."""
import json
import math
import os
import time

TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}   # (research/equip_scrolled/build.py)
# IDENT_MIN: the identical sales by other sellers a copy's group needs. 3 since 2026-12-10 ~17:00 (owner: "for equipments,
# we will increase this to 3 identical sales minimum going forward from 2"; OWNER_DECISIONS 164). 2 from the one-formula
# fair (owner, 2026-12-07:
# "lets choose 2+ identical sales with new fair and 60k minimum for fair as the equipment buying requirements. of course
# 15k profit and excluding the ones in the list of not traded"; 3 before): in 14 days 5 buys from 2-sale groups made
# +3.9M with no loser; 13 from 1-sale groups lost 7.5M net, the worst the highest fairs, so no fair floor saves them.
IDENT_MIN, IDENT_HL, MIN_ASKS, ASK_Q = 3, 5, 3, 10   # IDENT_MIN 3 again since 2026-12-14 (owner: "lets bring equipments back
#   up to 3 identical sales minimum"; OWNER_DECISIONS 208); 2 from 2026-12-13 (owner: "lets reduce equipment to atleast 2
#   identical sales from 3"; OWNER_DECISIONS 201; 3 before). (The other three were the fair
# before 2026-12-07's, half every 5 sales and the 10th percentile of 3+ asks: only its replays in research/ read them)
MIN_FAIR, CONS_N = 0, 10    # MIN_FAIR 0, no floor, since 2026-12-13 (owner: "lets remove minimum fair floors rule"; OWNER_DECISIONS 201); was
#   (the tab's MIN_FAIR and CONS_N) 100,000 from 2026-12-09, owner:
# "also lets set minimum equipment fair we trade to be 100k+"; 60,000 from 2026-11-28, owner: "i want to make each trip
# worthwhile": under it a trip made ~32k and its copy took ~13 h to sell, scrolls ~47k in under an hour; was 40,000, which
# NX pieces and star sets keep: buyer.PIECE_MIN_FAIR)
STOOD_D = 3                                           # the buy cap's asks: each copy's latest listing, read in this many days
ASK_MAX = 10                                          # an ask over this many times the sales' weighted median: no offer
import fair_formula as F
import buy_rule as _BR   # (its cap: the S-curves' own, 0.80 x our list price; buy_rule imports nothing at load)
CURVE = {"lo": 0.4239, "hi": 0.8148, "mid": 383_592, "g": 3.4832, "cap": 0.75}   # the cheapest 3.5% of price / base
#  (cap: equipment's own 0.75 since 2026-12-13, with the N + 1 chance above (owner: "we have .75 cap and we stay with min
#  40k profit"); was buy_rule.S_CEILING, 0.80, which every other kind keeps)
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
HALF_D, CHANCE_A = 4, 1        # the buy rule: a sale's weight halves every HALF_D days; chance = N / (N + CHANCE_A), 1 since
#                                  2026-12-13 (2 before), N the sales N + the quotes N
# (MIN_FAIR is on sell, our list fair, since 2026-11-28 evening: one fair to buy and to sell.) No demand discount since
# 2026-12-06 (owner: "remove the demand cut"; research/scurve_refit/demand_cut_n_all.py: the fitted K was 0); its code
# and the old buy rule's stale cap removed 2026-12-08 (owner: "remove all the dead code").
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


def price(group, seller, serial, now_ms=None, ours=(), min_n=IDENT_MIN):
    """{n, na, fair, c1, sell, stood, fair_used, bid, value, N, chance, base, s_med, s_n, q_med, q_n, s_w} of a copy
    of this group (c1: its cheapest live ask; s_med, s_n, q_med, q_n, s_w: the formula's four numbers and the sales
    median's share) (the table's {"s":
    [[price, seller, serial, t]] its sales in time order (t: ms), "a": [[price, seller, serial]] its live asks, "w":
    the same of the copies listed in the last STOOD_D days and not seen sold, each at its latest listing; "s0": its
    sales before those of "s", for the sales median alone (a group whose N asks for more than the last 20); "ns", "nt":
    its sales N and that N's time; "q", "nq", "nqt": its quote median, N and time}) offered by seller, or None under
    min_n sales. ours: the serial keys of copies that are no sale, offer or unsold copy to price by
    (store.equip_fair: the ones we hold). now_ms: now (a test's). min_n: IDENT_MIN to buy (decide); 1 for a copy we
    hold (store._equip_price: owner, 2026-12-10: "3 identical sales yes that is to price buy trigger. but you shouldn't
    use that a filter to not sell an item")."""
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
    s_half = F.half_n(n_new, F.SALES)
    s_med = F.wmedian(older + [math.log10(p) for p in sales], s_half)
    s_used = min(len(older) + n, max(int(6 * s_half), 20))   # (the sales the median read: F.wmedian's window; the
    #                                                          Variants tab shows them, owner 2026-12-12)
    q, nq = group.get("q"), F.n_at(group.get("nq") or 0.0, group.get("nqt"), now)
    fair = F.fair_min(s_med, math.log10(q) if q else None, F.PREMIUM["equipment"])   # (every kind but NX: the lower of
    #                                                                                     the two, owner 2026-12-10)
    asks = [math.log10(p) for p, s, c in group["a"] if other(s, c)]
    asks = [a for a in asks if a <= s_med + math.log10(ASK_MAX)]
    fair = fair_formula = 10 ** fair
    # the credible low (fair_formula.credible_low; owner, 2026-12-10: "fair = lower of today's and the credible low"):
    # the table's "cl", worked out by the server on the formula's fair; the fair (the store's list fair, "sell",
    # "stood") is the lower of the two; the bid is not on it (OWNER_DECISIONS 179, below)
    cl = group.get("cl")
    if cl and cl < fair:
        fair = float(cl)
    c1 = round(10 ** min(asks)) if asks else None
    stood = [p for p, s, c in group.get("w", ()) if other(s, c)]
    stood = min(stood) if stood else None
    # the buy rule (owner, 2026-12-09, "Build C as is"; research/equip_review): the S-curve on the fair x the chance it
    # sells, the chance on the sales N as of the group's newest sale (n_new, the median window's: flat between sales;
    # the N faded to now slid the bid down every hour and jumped it at each sale). No cap at the cheapest copy unsold in
    # 3 days (one vanished copy, or one we bought, held the bid at a fraction of fair for days) and no cut to another
    # seller's cheaper ask: the 12.5% buy line (low_offers) refuses a price over 0.875 x a cheaper offer of the last 60 minutes.
    # "sell" (the store's list fair, store.equip_fair) and "stood" (its price-down after UNSOLD_H) stay as they were.
    # The bid is the lowest of three apart, none on another (owner, 2026-12-10, OWNER_DECISIONS 179: "split them out so
    # its lower of those scenarios not combined"): the S-curve on the formula's fair x the chance, the credible low itself,
    # and the server's 12.5% line (low_offers).
    # The chance's N (owner, 2026-12-13): the sales N as of the newest sale plus the quotes N as of the newest quote (the
    # table's own, not faded to now: flat between quotes as the sales N is between sales)
    n_chance = n_new + (group.get("nq") or 0.0)
    chance = n_chance / (n_chance + CHANCE_A)
    # the blend (owner, 2026-12-13: "if both credible low and cheapest copy is above the fair (lower of 2 medians), you use
    # fair is the blended sales and quotes median based on the fair formulation we have. Equipments still progress as
    # normal"; OWNER_DECISIONS 207): the list fair is fair_formula.fair's blend (NX's), the credible low and the cheapest
    # identical copy over our bid both over the formula's fair; then as before (under the credible low and, under 10
    # sales, the cheapest copy).
    # The bid on our list price, "sell" (owner, 2026-12-14: "base = formula fair x chance -> formula fair should be Sell
    # price instead ... the bid is always a direct reflection of what the immediate listing sell price is";
    # OWNER_DECISIONS 212): base = sell x chance. "sell" counts the copies over our bid (an ask we would buy ourselves is
    # a bargain, no offer), so the two are settled in turns from the highest list fair down: each turn's lower bid lets
    # more asks in, a lower sell, never a higher one; at most one turn an ask. Under sell (itself under the credible
    # low), the credible low is no cap of its own any more (OWNER_DECISIONS 179's).
    blend = 10 ** F.fair(s_med, ns, math.log10(q) if q else None, nq, F.PREMIUM["equipment"])
    fair0 = fair
    bid = None
    for _ in range(len(asks) + 2):
        match = [10 ** a for a in asks if bid is not None and 10 ** a > bid]
        fair = min(blend, float(cl)) if cl and cl > fair_formula and (bid is None or match and min(match) > fair_formula) \
            else fair0
        sell = min(fair, min(match)) if match and n < CONS_N else fair
        base = sell * chance
        new_bid = share(base) * base
        if new_bid == bid:
            break
        bid = new_bid
    # the price-down's two (store.equip_fair after UNSOLD_H) over our bid only (owner, 2026-12-10: "fix the 3h price down
    # that didn't remove bargain items"): a copy we'd buy ourselves is no price to sell at
    c1b = round(min(match)) if match else None
    stoodb = [p for p in (group.get("w") or ()) if other(p[1], p[2]) and p[0] > bid]
    stoodb = min(p[0] for p in stoodb) if stoodb else None
    return {"n": n, "na": len(asks), "fair": fair, "c1": c1, "sell": sell, "stood": stood, "c1b": c1b, "stoodb": stoodb,
            "fair_formula": fair_formula, "cl": cl,
            "value": v, "N": ns, "chance": chance, "chance_n": n_chance, "base": base, "fair_used": base, "bid": bid,
            "s_med": 10 ** s_med, "s_n": ns, "q_med": q, "q_n": nq, "s_w": F.weight(ns, nq) if q else 1.0,
            "s_half": s_half, "s_used": s_used}


def price_held(item_groups, key, seller, serial, now_ms=None, ours=()):
    """price() of a copy we hold, to sell (store._equip_price; the Buyers tab's list fair, buyers.copy_now): every
    tradable copy gets one (owner, 2026-12-10: "there should be no equipments or items that shouldn't be able to be
    priced unless its untradable ... the 3 limit is just to buy it"). Its own group's from 1 sale by another seller
    (IDENT_MIN is the buy trigger's alone); none (its stats and slots left never sold to another, or only to us): the
    nearest group of the item's (each stat's difference, slots left as a stat, over that stat's spread among the item's
    groups, summed), the lowest fair of the nearest, its "near" that group's key and its "sell" its fair (another
    stats' asks are no offer of this copy: no c1, c1b, stood or stoodb). None: no key or no group of the item priced.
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
    q.update(sell=q["fair"], c1=None, c1b=None, stood=None, stoodb=None, near=best[2])
    return q


# The base copies bought at any list fair, under MIN_FAIR too ({item id: copy key}): none since 2026-12-10 (owner: "yes
# drop the exception", after a base Pansy Earrings bought at 18,500 sold at 18,799 by the 3 h price-down, its credible-low
# fair 44,444, its bid 18,699). From 2026-12-05 ("for the two equipments, it is the base versions and any versions that has
# fair of 60k or higher") they were Pansy Earrings' (3 CD, 35 MDEF, 5 MP, 5 slots) and Blue Sauna Robe's (1 STR / DEX /
# INT / LUK, 10 HP, 10 MP, 75 WDEF, 10 slots); every copy of them now needs MIN_FAIR, as any equipment.
BASE_ANY_FAIR = {}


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
    if not _BR.traded_enough(p["N"], p["fair"]):   # (owner, 2026-12-10: every item but NX)
        return False, f"sales N {p['N']:.2f} x fair {p['fair']:,.0f} at most {_BR.TRADED_MIN:,}", p
    if price_each > p["bid"]:
        return False, (f"over the bid {p['bid']:,.0f} (our list fair {p['sell']:,.0f}, chance {p['chance']:.2f} on N {p['chance_n']:.1f}, "
                       f"sales + quotes, base {p['base']:,.0f})"), p
    return True, "the Equipment tab's rule buys it", p


def self_check():
    traded_min = _BR.TRADED_MIN
    _BR.TRADED_MIN = 0   # (the cases below are about the bid; the 1M filter's own at the end)
    assert copy_key({"Weapon Attack": {"value": 7}, "Remaining Enhancements": {"value": 0}, "Type": "Bow"}) == \
        key_of({"WATK": 7}, 0)
    assert wmedian([1.0, 2.0, 3.0], [1, 1, 1]) == 2.0
    g = {"s": [[100, "a", "01"], [200, "b", "02"], [300, "c", "03"], [400, "x", "04"]], "a": []}
    assert price(g, "x", None)["n"] == 3 and price(g, "a", None) is not None   # (3 others' sales: IDENT_MIN 3)
    assert price(g, "a", "03") is None and price({"s": g["s"][:3], "a": []}, "a", "03") is None   # (2 and 1 left: under IDENT_MIN 3)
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
    # the unsold copies of the last days: "stood", for the store's price-down (store.equip_fair), never the bid since
    # 2026-12-09 (the buy line refuses a price over a cheaper offer); the copy's own seller's and its own reading don't count
    g = {"s": [[750_000, "a", "01"], [750_000, "b", "02"], [650_000, "c", "03"]], "a": [],
         "w": [[199_999, "d", "04"], [150_000, "e", "05"]]}
    p = price(g, "x", None)
    # (a table without sale times: each sale weighs 1, N = 3, chance 3 / (3 + CHANCE_A))
    assert p["fair"] > 700_000 and p["stood"] == 150_000 and p["value"] == 750_000 and abs(p["chance"] - 3 / (3 + CHANCE_A)) < 1e-12
    assert abs(p["base"] - p["fair"] * 3 / (3 + CHANCE_A)) < 1e-6 and p["fair_used"] == p["base"] and p["bid"] > 150_000
    assert abs(p["bid"] - share(p["base"]) * p["base"]) < 1e-6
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
    assert abs(p["base"] - p["sell"] * 5 / (5 + CHANCE_A)) < 1e-6   # (to buy: our list price x the chance, since 2026-12-14)
    # an ask at or under our own bid is a bargain (we'd buy it ourselves): no rival to undercut; over it, one
    p = price(dict(slain, a=[[300_000, "x", "07"]], w=[]), "Growths", "06")
    assert p["bid"] > 300_000 and p["sell"] == p["fair"]
    q = price(dict(slain, a=[[300_000, "x", "07"]], w=[[300_000, "x", "07"]]), "Growths", "06")   # (it stood unsold: the bid the same)
    assert q["bid"] == p["bid"] and q["stood"] == 300_000 and q["sell"] == q["fair"]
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
    assert abs(p["base"] - p["fair"] * n6 / (n6 + CHANCE_A)) < 1e-6 and abs(p["bid"] - share(p["base"]) * p["base"]) < 1e-6
    assert round(p["sell"]) == 210_000   # (our list fair: no demand cut)
    # six days on with no sale: every weight down alike, the value the same; the chance stands at the newest sale's N
    # (owner, 2026-12-09: the bid flat between sales, not sliding down every hour)
    later = price(g, "x", None, now_ms=12 * D_)
    assert later["value"] == 210_000 and abs(later["N"] - n6 * 0.5 ** (6 / HALF_D)) < 1e-12
    assert abs(later["chance"] - p["chance"]) < 1e-12 and abs(later["bid"] - p["bid"]) < 1e-6
    assert decide(tab, 1, st_, p["bid"], "x", None, now_ms=6 * D_)[0] and decide(tab, 1, st_, p["bid"] - 1, "x", None, now_ms=12 * D_)[0]
    ok, why, q = decide(tab, 1, st_, p["bid"] + 1, "x", None, now_ms=12 * D_)
    assert not ok and why.startswith("over the bid") and f"chance {later['chance']:.2f}" in why and q is not None
    assert price({"s": [r[:3] for r in g["s"]], "a": []}, "x", None)["N"] == 4   # (no times: each sale 1)
    # the owner's case: a +10 attack Work Gloves 9 days after its last sale, offered at 3M on a fair of 28.5M: still bought
    wg = {"s": [[33_000_000, "a", "01", 0], [28_499_999, "b", "02", 1], [26_499_999, "c", "03", 2], [26_400_000, "d", "04", 3],
                [29_999_999, "e", "05", 4]], "a": []}
    # the cheapest other listing and the cheapest unsold copy as they are (no demand cut since 2026-12-06)
    ts = {"s": [[100_000, "a", "01", 1 * D_], [100_000, "b", "02", 2 * D_], [100_000, "c", "03", 3 * D_]],
          "a": [[90_000, "r", "09"]], "w": [[80_000, "q", "08"]]}
    p0 = price(ts, "x", None, now_ms=10 * D_)
    assert round(p0["fair"]) == 100_000 and p0["c1"] == 90_000 and round(p0["sell"]) == 90_000 and p0["stood"] == 80_000
    # the 100k floor on our list fair (MIN_FAIR since 2026-12-09): 110,000 sales are over it; 96,000 ones not
    low = {"s": [[110_000, "a", "01", 1 * D_], [110_000, "b", "02", 2 * D_], [110_000, "c", "03", 3 * D_]], "a": []}
    assert decide({"items": {"1": {key: low}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)[0]
    lower = {"s": [[96_000, "a", "01", 1 * D_], [96_000, "b", "02", 2 * D_], [96_000, "c", "03", 3 * D_]], "a": []}
    assert decide({"items": {"1": {key: lower}}}, 1, st_, 5_000, "x", None, now_ms=3.5 * D_)[0]   # (no floor since 2026-12-13: MIN_FAIR 0)
    # the cap: never a bid over 0.75 x fair used (0.80 until 2026-12-13), however high the S runs (owner, 2026-11-27); so never over 0.80 x the
    # fair (the bid on the fair since 2026-12-09; on our list fair from 2026-11-28 evening)
    assert share(1e9) == CURVE["cap"] and share(40_000) < CURVE["cap"]
    for grp in (g, slain, ts, wg, many):
        q = price(grp, "x", None, now_ms=216 * H_)
        assert q["bid"] <= CURVE["cap"] * q["fair"] + 1e-6 and q["fair_used"] == q["base"]
    # the owner's case: 9 days after its 5 sales (N 5 x 0.5 ^ (9 / HALF_D)) still a buy at 3M on a value of 28.5M; the
    # chance on the N as of its newest sale, 5
    p = price(wg, "x", None, now_ms=216 * H_)
    n9 = 5 * 0.5 ** (9 / HALF_D)
    assert p["value"] == 28_499_999 and abs(p["N"] - n9) < 1e-6 and abs(p["chance"] - 5 / (5 + CHANCE_A)) < 1e-6
    assert p["bid"] > 3_000_000 and decide({"items": {"1": {key: wg}}}, 1, st_, 3_000_000, "x", None, now_ms=216 * H_)[0]
    # the fair (fair_formula.fair_min since 2026-12-10, every kind but NX): the lower of the sales median and Q / 1.10;
    # a table without the quote side: the sales median (s_w, the blend's weight, still reported)
    fq = {"s": [[100_000, "a", "01", 0], [100_000, "b", "02", 0], [100_000, "c", "03", 0]], "a": [], "ns": 3.0, "nt": 0,
          "q": 220_000, "nq": 30.0, "nqt": 0}
    p, w = price(fq, "x", None, now_ms=0), 3 / (3 + 0.1 * 30)
    assert abs(p["s_w"] - w) < 1e-12 and abs(p["fair"] - 100_000) < 1e-3 and p["q_med"] == 220_000   # (S the lower)
    # the chance's N: the sales N 3 plus the quotes N 30 (owner, 2026-12-13); four days on with no sale or quote, both held
    # at their newest point's value (the fair's weight, s_w, fades both to now as before)
    assert abs(p["chance"] - 33 / 34) < 1e-12 and abs(p["chance_n"] - 33) < 1e-12
    later = price(fq, "x", None, now_ms=4 * 86_400_000)
    assert abs(later["chance"] - 33 / 34) < 1e-12 and abs(later["q_n"] - 15) < 1e-12 and abs(later["s_n"] - 1.5) < 1e-12
    assert abs(price(dict(fq, q=99_000), "x", None, now_ms=0)["fair"] - 90_000) < 1e-3   # (Q / 1.10 the lower)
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
    # the chance on the group's N (one N with the fair, 2026-12-08), not the 20 rows'
    busy = {"s": [[800_000, "a", f"{i:02d}", 0] for i in range(11)] + [[250_000, "b", f"{i:02d}", 0] for i in range(11, 20)],
            "a": [], "ns": 200.0, "nt": 0}
    assert round(price(busy, "x", None, now_ms=0)["s_med"]) == 250_000
    busy["s0"] = [[800_000, "c", f"1{i:02d}", 0] for i in range(100)]
    p = price(busy, "x", None, now_ms=0)
    assert round(p["s_med"]) == 800_000 and p["n"] == 20 and abs(p["N"] - 200) < 1e-9   # (the chance on the fair's N: 200, not the rows' 20)
    assert abs(p["chance"] - 200 / 201) < 1e-12
    assert round(price(busy, "x", None, now_ms=8 * 86_400_000)["s_med"]) == 800_000   # (8 quiet days: the same median)
    # the credible low (owner, 2026-12-10): the table's "cl" under the formula's fair is the fair (the list fair and the
    # price-down's); the bid on our list price (OWNER_DECISIONS 212), so under it too; over the formula's fair, nothing
    # changes
    cg = {"s": [[2_500_000, k, f"{i:02d}", 0] for i, k in enumerate("abcde")], "a": [[1_000_000, "z", "90"], [2_005_000, "y", "91"]],
          "w": [[1_000_000, "z", "90"], [2_005_000, "y", "91"]], "ns": 5.0, "nt": 0}
    base = price(cg, "x", None, now_ms=0)
    p = price(dict(cg, cl=2_005_000), "x", None, now_ms=0)
    assert round(base["fair"]) == 2_500_000 and p["fair"] == 2_005_000 and p["fair_formula"] == base["fair"] and p["cl"] == 2_005_000
    assert round(p["sell"]) == 2_005_000 and abs(p["base"] - p["sell"] * p["chance"]) < 1e-6
    assert round(base["sell"]) == 2_005_000 and p["bid"] == base["bid"]   # (without it the 2,005,000 copy: the same list price)
    lowcl = price(dict(cg, cl=900_000), "x", None, now_ms=0)   # (a credible low of 900,000: our list price, the bid under it)
    assert lowcl["sell"] == 900_000 and abs(lowcl["bid"] - share(lowcl["base"]) * lowcl["base"]) < 1e-6 and lowcl["bid"] < 900_000
    assert price(dict(cg, cl=3_000_000), "x", None, now_ms=0)["fair"] == base["fair"]
    # the blend (owner, 2026-12-13): the credible low and the cheapest copy over our bid both over the formula's fair (2.5M,
    # the sales side; the quotes' 3.3M / 1.10 = 3.0M): the list fair the blend, w = 5 / (5 + 0.1 x 50) = 0.5; the bid on it
    bq = dict(cg, q=3_300_000, nq=50.0, nqt=0, cl=3_200_000, a=[[1_000_000, "z", "90"], [3_250_000, "y", "91"]])
    pb = price(bq, "x", None, now_ms=0)
    assert round(pb["fair_formula"]) == 2_500_000 and round(pb["fair"]) == 2_738_613 and pb["sell"] == pb["fair"]
    assert abs(pb["base"] - pb["sell"] * pb["chance"]) < 1e-6 and pb["bid"] > price(dict(bq, cl=None), "x", None, now_ms=0)["bid"]
    assert round(price(dict(bq, cl=None), "x", None, now_ms=0)["fair"]) == 2_500_000   # (no credible low: the formula's)
    assert round(price(dict(bq, cl=2_600_000), "x", None, now_ms=0)["fair"]) == 2_600_000   # (the blend under the credible low)
    assert round(price(dict(bq, a=[[2_400_000, "y", "91"]]), "x", None, now_ms=0)["fair"]) == 2_500_000   # (a cheaper copy: as before)
    # the price-down's two over our bid only: the 1,000,000 copy is under the bid, a bargain (no c1b / stoodb from it)
    assert p["c1"] == 1_000_000 and p["stood"] == 1_000_000 and p["c1b"] == 2_005_000 and p["stoodb"] == 2_005_000
    assert price(dict(cg, a=[[1_000_000, "z", "90"]], w=[[1_000_000, "z", "90"]]), "x", None, now_ms=0)["c1b"] is None
    # the 1M filter (owner, 2026-12-10; off since that day, TRADED_MIN 0): when on, sales N x fair at most TRADED_MIN,
    # never bought; over it, as before
    _BR.TRADED_MIN = 1_000_000
    k5 = key_of({"WATK": 7}, 0)
    thin = {"s": [[300_000, k, f"{i:02d}", 0] for i, k in enumerate("abc")], "a": [], "ns": 3.0, "nt": 0}   # (N 3 x 300k)
    ok, why, q = decide({"items": {"1": {k5: thin}}}, 1, st_, 1_000, "x", None, now_ms=0)
    assert not ok and why.startswith("sales N 3.00 x fair 300,000") and q is not None
    assert decide({"items": {"1": {k5: dict(thin, ns=4.0)}}}, 1, st_, 1_000, "x", None, now_ms=0)[0]   # (N 4 x 300k: 1.2M)
    _BR.TRADED_MIN = 0   # (off, as live: the thin copy is a buy again)
    assert decide({"items": {"1": {k5: thin}}}, 1, st_, 1_000, "x", None, now_ms=0)[0]
    _BR.TRADED_MIN = traded_min
    print("equip_feed self-check ok")


if __name__ == "__main__":
    self_check()
