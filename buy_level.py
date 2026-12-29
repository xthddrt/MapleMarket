"""OUR BUY LEVEL: the most we'd pay for one of something by the rules that buy for us today, now and at every moment of its
past (owner, 2026-12-15): the Fair tab's item, the Variants tab's equipment copy.

No rule lives here: the numbers are pricing.py's (steps 1 to 5) and equip_feed.py's, asked as the buyers ask them.
  item_level     an item now, from its row of the feed (its fair after step 2) and the lowest other offer of the last hour
  copy_level     an equipment copy now, from equip_feed.price's numbers
  feed_row       step 2 on a row of the formula's feed (the server's live feed, central_server.feed_cl, is made with it)
  replay         the past: the sales and offers of the thing in time order (level_store.py reads them), and the level
                 looked at every 15 minutes (STEP) on what was known then: the sales and quote medians and their N
                 (fair_formula), the other sellers' offers of the hour (low_offers.Store itself; a copy's credible low: the
                 copies read in the last 24 hours, research/lean/sales_fair.asks_of), a new item's cut as of then. An offer
                 today's rules would have bought is taken out of "the others' offers" when it is read, as the server does
                 when it sends an order (low_offers.take), and so is one we did order
A level: {"pay": the most we'd pay each (0: we wouldn't buy), "why": what sets it, "on": the price it is worked out on,
"chance": the chance it sells, "fair": the blend of then}. why:
  cap      the kind's cap x price x chance
  profit   what leaves the minimum profit
  line     the buy line: pricing.BUY_LINE x the cheapest other offer of the hour
  sales    too few sales known to buy
  never    an item we don't trade
  held     held_level's
"cap 1/2", "profit 3/4": an equipment copy of 1 or 2 identical sales, with its share of the bid (OWNER_DECISIONS 308).
An offer is judged beside the OTHER sellers' offers: the level drawn is the one for a seller with nothing else of it on offer.

The past stays as drawn (level_store.py): by the rules, our trade list and the game's item table of the day it was drawn,
SHARE_FROM aside. What we really paid then went by the rules of the time.

    python buy_level.py     its self-check
Standard library only; times in ms."""
import bisect
import math
import threading
import time

import equip_feed as EF
import fair_formula as F
import low_offers
import pricing as P
import trade_items

MIN, HOUR, DAY = 60_000, 3_600_000, 86_400_000
STEP = 15 * MIN    # between two looks at a level back in time (the refresh comes every 15 minutes)
LINE_ON = True     # the buy line's switch, the server's file low_line_on (central_server and level_store set it)
NEAR = 0.003       # a level this close to the line's last point is that point still
LIVE_H = 6                            # (research/lean/sales_fair.LIVE_H: a copy read this recently is listed now)
COUPON = 2430045   # (research/lean/feed.PALETTE_COUPON: its fair / 5 is the least an NX piece's fair is)
SLACK = low_offers.TAKE_SLACK_MS
OURS = {s.lower() for s in trade_items.OUR_SELLERS}   # (their offers count as anyone's, OWNER_DECISIONS 251; never bought)


# ---------- now ----------
def feed_row(r, now_ms, credible, cheapest):
    """(a row of the formula's feed after step 2 as of now_ms, whether its fair went down): its "fair" the lower of the
    formula's and its credible low (credible: key, at, over -> it; low_offers.Store.credible), and "list_fair", what a buy
    is judged on, when the credible low and the cheapest other offer (cheapest, the same) are both over the formula's
    fair: the lower of the blend and the credible low (owner, 2026-12-13; OWNER_DECISIONS 207). `over`: pricing.bargain.
    An equipment row, and a kind other sellers' offers never move (NX): as it is."""
    r = dict(r)
    f, k = r.get("fair"), P.kind_of(r)
    if not f or r.get("item_id") is None or k == "Equipment" or P.KINDS[k]["offers"] is None:
        return r, False
    key, over = str(int(r["item_id"])), P.bargain(k, f, P.row_chance(r))   # (our buy level on the formula's fair: 223, 224)
    cl = credible(key, now_ms, over)   # (the last pricing.OFFERS_MIN minutes: every item kind's window)
    lf = P.list_fair(k, f, r.get("blend"), cl,
                     cheapest(key, now_ms, over) if cl is not None and cl >= f and r.get("blend") else None)
    r["fair_formula"], r["cl"] = f, cl
    if lf < f:
        r["fair"] = lf
    elif lf > f:
        r["list_fair"] = lf
    return r, lf < f


def _level(k, list_price, chance, new, fair, bid, low, blend=None, share=1.0):
    """The level of a bid (pricing.bid's) beside the buy line on low, the lowest other offer of the hour (None: none). blend:
    THE fair of then, for the charts' fair line. share: pricing.sales_share, the part of the bid paid; under 1 the why names it
    ("cap 1/2": the pages read the number of sales from it). The buy line comes after it, as the server judges an order."""
    on = (P.bid_on(list_price, fair) or 0.0) * new
    why = "cap" if P.KINDS[k]["cap"] * on * chance <= bid + 1e-6 and bid > 0 else "profit"
    if share < 1:
        bid, why = bid * share, f"{why} {P.share_label(share)}"
    if LINE_ON and low and bid > P.BUY_LINE * low:
        bid, why = P.BUY_LINE * low, "line"
    return {"pay": bid, "why": why, "on": on, "chance": chance, "fair": blend}


def held_level(key, blend):
    """What we really pay for a held item (the owner's hold list, trade_items.held_key; key: pricing.held_id's): pricing.held_bid, as
    pricing.units and equip_feed.decide_key judge it. Not the line's: item_level and copy_level go by the formula for a held one
    too (owner, 2026-12-21; OWNER_DECISIONS 307), and the pages note this beside it (central_server.held_now)."""
    return {"pay": P.held_bid(blend, key), "why": "held", "on": blend, "chance": None, "fair": blend}


SEEN_MS = 3 * DAY   # an offer of a held item read again within this long of its last read is no new one


def offerer(seller, serial=None):
    """Whose offer a held item's is, for held_points: its serial's, else its seller's; None: ours."""
    seller = (seller or "").lower()
    return None if seller in OURS else serial or seller


def held_points(offers, bought, since=0, points=0.0, until=math.inf):
    """The points our buys took off a held item's rate and new offers haven't brought back by until (ms), from points at since on.
    offers: [(t, offerer)] in time order, from SEEN_MS before since; one read within SEEN_MS of its last read is the same offer.
    bought: when we bought one that takes a point."""
    seen, moves = {}, [(t, 1) for t in bought if since < t <= until]
    for t, who in offers:
        if t > until:
            break
        if who is not None:
            if t > since and t - seen.get(who, -math.inf) > SEEN_MS:
                moves.append((t, 0))
            seen[who] = t
    for _, buy in sorted(moves):
        points = points + 1 if buy else max(0.0, points - 1 / P.HELD_OFFERS)
    return points


def held_fair(line):
    """t -> the fair of then by a line [(t, log10)]; before it: its first."""
    ts = [t for t, _ in line]
    return lambda t: 10 ** line[max(0, bisect.bisect_right(ts, t) - 1)][1]


def held_numbers(offers, line, bought, now, since=0, points=0.0):
    """A held item's numbers for pricing.held_rate as of now (ms): {"at": now, "a2", "a10": the averages of its fair over
    pricing.HELD_DAYS (on the hour), "points": held_points'}. line: its fair [(t, log10)] by the rule of now, begun well before the
    longer average (fair_formula.line_of); bought: our buys [(t, price each)], those at pricing.HELD_LOW x the fair of then or less
    taking no point; None: no fair."""
    if not line:
        return None
    fair = held_fair(line)
    a2, a10 = (sum(fair(now - k * HOUR) for k in range(24 * d)) / (24 * d) for d in P.HELD_DAYS)
    took = [t for t, each in bought if each > P.HELD_LOW * fair(t)]
    return {"at": now, "a2": round(a2), "a10": round(a10), "points": round(held_points(offers, took, since, points, now), 2)}


def item_level(row, low=None, at_ms=None):
    """The most we'd pay for one of an item (not equipment), from its feed row after step 2 (feed_row) and the lowest other
    offer of the last pricing.OFFERS_MIN minutes: pricing.units' answer, over every price at once; a held one's too by the
    formula, never held_level's."""
    p = P.row_price(row, low, at_ms)
    if row.get("n_sales") is not None and row["n_sales"] < P.KINDS[p["kind"]]["sales"]:
        return {"pay": 0.0, "why": "sales", "on": None, "chance": p["chance"]}
    return _level(p["kind"], p["list"], p["chance"], p["new"], row.get("fair"), p["bid"], low, row.get("blend"))


# When the server began to buy equipment copies of 1 or 2 identical sales, at a share of the bid (OWNER_DECISIONS 302). Before
# it 3 were needed, and a line keeps that rule there (no level under 3 sales, its fair from the first sale on): a new rule
# doesn't draw the past again (owner, 2026-12-15).
SHARE_FROM = 1_797_679_500_000   # 2026-12-19 05:25:00 CST, the deploy


def copy_sales_min(at_ms=None):
    """The identical sales a copy needs to be bought at all at at_ms (None: now): EF.BUY_MIN from SHARE_FROM, IDENT_MIN before."""
    return EF.BUY_MIN if at_ms is None or at_ms >= SHARE_FROM else EF.IDENT_MIN


def copy_level(p, low=None, at_ms=None, first_seen_ms=None):
    """The most we'd pay for an equipment copy of equip_feed.price's numbers p: equip_feed.decide_key's answer, over every
    price at once, and the buy line. p None (no identical sale by another seller) or of fewer sales than copy_sales_min of
    then: pay 0, "sales", its fair kept. A held copy too by the formula, never held_level's."""
    at = time.time() * 1000 if at_ms is None else at_ms
    if p is None or p["n"] < copy_sales_min(at):
        return {"pay": 0.0, "why": "sales", "on": None, "chance": None, "fair": p and p.get("blend")}
    p = EF.bid_now(dict(p), first_seen_ms, low, at)
    return _level(EF.K, p["list"], p["chance"], p["new"], p["fair_formula"], p["bid_full"], low, p.get("blend"), p["share"])


NEVER = {"pay": 0.0, "why": "never", "on": None, "chance": None}


# ---------- the past ----------
class Group:
    """The sales and quotes of one thing as known so far: each side's median and N (sales_fair's groups and Quotes)."""
    half = None   # (a one-off group's fair_formula.SALES_HALF_FIXED: Copy sets it)

    def __init__(self):
        self.s, self.ns, self.nt = [], 0.0, None     # [log price, price, seller, serial, t, slot]
        self.q, self.nq, self.nqt = [], 0.0, None    # [t, listing id, log price]
        self._s = self._q = None   # (sales(), quotes() of now)
        self.n = self.v = 0   # (v: another number after every change)

    def __setstate__(self, d):
        """A line saved on 2026-12-24 while our own stores' points counted twice ("two"; OWNER_DECISIONS 318, taken back by 319):
        each once again, the quotes' mark of ours gone."""
        two = d.pop("two", 1)
        self.__dict__.update(d)
        if two > 1:
            left = lambda t, u: 0.5 ** (max(0.0, u - t) / F.HALF_MS)   # noqa: E731
            self.ns = max(0.0, self.ns - sum(left(r[4], self.nt) for r in self.s if (r[2] or "").lower() in OURS))
            self.nq = max(0.0, self.nq - sum(left(r[0], self.nqt) for r in self.q if len(r) > 3))
            self.q = [r[:3] for r in self.q]
        self._s = self._q = None   # (worked out again by the rules of now)

    def sale(self, t, price, seller, serial, slot=None):
        """slot: the shop's slot it sold from: a later read's sale of it replaces the kept one (sales_fair.add_sale)."""
        for i in range(len(self.s) - 1, -1, -1) if slot is not None else ():
            if self.s[i][5] == slot:
                self.ns = max(0.0, self.ns - 0.5 ** (max(0.0, self.nt - self.s[i][4]) / F.HALF_MS))
                del self.s[i]
                self.n -= 1
                break
        i = len(self.s)
        while i and self.s[i - 1][4] > t:   # (at its own time, as sales_fair.add_sale: our ledger's come in late, own_sales.py)
            i -= 1
        self.s.insert(i, [math.log10(price), price, seller, serial, t, slot])
        del self.s[:-F.keep(F.SALES)]
        self.n += 1
        self.v += 1
        self.ns, self.nt = F.add_n(self.ns, self.nt, t)
        self._s = None

    def quote(self, t, rid, lp):
        self.v += 1
        i = len(self.q)
        while i and self.q[i - 1][0] > t:
            i -= 1
        self.q.insert(i, [t, rid, lp])
        del self.q[:-F.keep(F.QUOTES)]
        self.nq, self.nqt = F.add_n(self.nq, self.nqt, t)
        self._q = None

    def drop(self, rid):
        """A quote out again: an offer we took is no seller's price any more (sales_fair.Quotes.drop)."""
        for i, (t, r, _) in enumerate(self.q):
            if r == rid:
                del self.q[i]
                self.v += 1
                self.nq = max(0.0, self.nq - 0.5 ** (max(0.0, self.nqt - t) / F.HALF_MS)) if self.q else 0.0
                self.nqt, self._q = self.nqt if self.q else None, None
                return

    def sales(self):
        """(median log, share of the N left to it) of the sales after the cut (fair_formula.CUT); (None, 1): none."""
        if self._s is None and self.s:
            self._s = F.cut_sales([r[0] for r in self.s], self.half or F.half_n(self.ns, F.SALES))[:2]
        return self._s or (None, 1.0)

    def quotes(self):
        """The same of its offers."""
        if self._q is None and self.q:
            self._q = F.cut_quotes([r[2] for r in self.q], self.nq)[:2]
        return self._q or (None, 1.0)

    def S(self):
        return self.sales()[0]

    def Q(self):
        return self.quotes()[0]


class Lows(low_offers.Store):
    """The hour's offers, kept between two replays (level_store: a pickle holds no lock)."""

    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if k != "lock"}

    def __setstate__(self, d):
        self.__dict__.update(d, lock=threading.Lock())


class Item:
    """One item's level as of any moment, asked in time order. info: {"item_id", "group" (trade_items.item_group's),
    "fair_kind" (pricing.fair_kind's), "first_seen_ms"}; floor: at ms -> the least fair of an NX piece, or None."""
    memory = (P.OFFERS_MIN + 10) * MIN   # a level moves by itself this long after the last event (offers grow old)

    def __init__(self, info, floor=None):
        self.i, self.g, self.lows, self.floor = info, Group(), Lows(), floor
        self.key = str(info["item_id"])
        self._top = None

    def __getstate__(self):   # (no answer worked out by the rules of then: the next ones may be others)
        return {k: v if k not in ("floor", "_top", "_key", "_p") else None for k, v in self.__dict__.items()}

    def sale(self, t, price, seller, serial, slot=None):
        self.g.sale(t, price, seller, serial, slot)
        self._top = None

    def quote(self, t, rid, lp):
        self.g.quote(t, rid, lp)
        self._top = None

    def row(self, t):
        """The formula's feed row of the item as of t (sales_fair.run's numbers, research/lean/feed.build's row)."""
        g, k = self.g, self.i["fair_kind"]
        (s, ks), (q, kq) = g.sales(), g.quotes()   # (after the cut: fair_formula.CUT)
        if s is None:
            return None
        ns, nq = F.n_at(g.ns, g.nt, t) * ks, F.n_at(g.nq, g.nqt, t) * kq
        f = 10 ** P.fair(k, s, ns, q, nq, F.own(self.key))
        blend = max(f, 10 ** P.blend(k, s, ns, q, nq, F.own(self.key)))
        least = self.floor(t) if self.floor else None
        f = max(f, least or 0.0)
        return {"item_id": self.i["item_id"], "group": self.i["group"], "fair": f, "blend": blend, "n_sales": g.n,
                "chance": P.chance(g.ns * ks, g.nq * kq, f), "first_seen_ms": self.i.get("first_seen_ms")}

    def level(self, t, seller_id=None, seller=None):
        r = self.row(t)
        if r is None:
            return {"pay": 0.0, "why": "sales", "on": None, "chance": None}
        return item_level(feed_row(r, t, self.lows.credible, self.lows.cheapest)[0],
                          P.low_of(self.lows.lows(self.key, t, seller_id, seller)), t)

    def top(self, t):
        """The most the level can be, whatever the other sellers offer (only an offer at or under it is judged)."""
        if self._top is None:
            r = self.row(t)
            self._top = P.row_price(r, None, t)["bid"] if r else 0.0
        return self._top

    def read(self, t, seller_id, seller, rows):
        """One read of a shop: its listings of the item into the hour's offers, and those today's rules buy out again."""
        self.lows.add_scan(t, seller_id, seller, rows, ())
        self._buys(t, seller_id, seller, rows)

    def _buys(self, t, seller_id, seller, rows):
        s = self.g.S()
        if (seller or "").lower() in OURS or s is None:   # (we never buy from our own store: buyer.own_store)
            return
        # (a kind whose fair is the lower of its two medians never pays more than the cap on the sales median: no quote
        #  median worked out for a dearer offer, nearly all of them)
        most = P.KINDS[self.i["fair_kind"]]["cap"] * 10 ** s * 1.001 if P.KINDS[self.i["fair_kind"]]["fair"] == "lower" else math.inf
        for r in rows:
            if r["sold"] or not r["pe"] or r["pe"] > most or r["pe"] > self.top(t):
                continue
            if r["pe"] <= self.level(t, seller_id, seller)["pay"]:
                self.ordered(t, seller_id, seller, r["pe"], r.get("sk"))

    def ordered(self, t, seller_id, seller, price, sk=None):
        self.lows.take(t, seller_id, seller, self.key, price)


class Copy(Item):
    """The same for an equipment copy (an item, its stats and slots left): the buyers' table's group as of t."""
    memory = P.KINDS[EF.K]["offers"] * MIN + STEP

    def __init__(self, info, ck):
        super().__init__(info)
        self.ck, self.key = ck, f"{info['item_id']}|{ck}"
        self.g.half = F.SALES_HALF_FIXED.get(self.key)
        self.asks = {}       # serial -> (t, seller, price): each copy's latest unsold listing (sales_fair's ask table)
        self.quoted = {}     # (serial, price) -> [(t, listing id)]
        self._key = self._p = None

    def __setstate__(self, d):   # (a line saved before its one-off, level_store's: the one-off of now from here on)
        self.__dict__.update(d)
        self.g.half, self.g._s = F.SALES_HALF_FIXED.get(self.key), None
        for _, rid, lp in list(self.g.q) if self.key in F.PRICE_MAX else ():
            if 10 ** lp > F.PRICE_MAX[self.key] * (1 + 1e-9):
                self.g.drop(rid)

    def sale(self, t, price, seller, serial, slot=None):
        if price <= F.PRICE_MAX.get(self.key, math.inf):
            super().sale(t, price, seller, serial, slot)
        self.moved(t, serial)

    def moved(self, t, serial):
        """The copy of this serial is no offer of this copy type any more: sold, or seen again with other stats."""
        if serial in self.asks and self.asks[serial][0] <= t:
            del self.asks[serial]

    def quote(self, t, rid, lp, sk=None, price=None):
        if 10 ** lp > F.PRICE_MAX.get(self.key, math.inf) * (1 + 1e-9):   # (the log's rounding)
            return
        super().quote(t, rid, lp)
        if sk:
            self.quoted.setdefault((sk, price), []).append((t, rid))
            if len(self.quoted) > 2 * F.keep(F.QUOTES):   # (those the median still holds: the others are out of it anyway)
                held = {r for _, r, _ in self.g.q}
                self.quoted = {k: v for k, v in self.quoted.items() if any(r in held for _, r in v)}

    def _offers(self, t):
        """([price, seller, serial] of each copy listed now, each other seller's cheapest of the credible low's hours)."""
        a, c, live, window = [], {}, t - LIVE_H * HOUR, t - P.KINDS[EF.K]["offers"] * MIN
        old = [sk for sk, v in self.asks.items() if v[0] < live and v[0] < window]
        for sk in old:
            del self.asks[sk]
        for sk, (at, who, p) in self.asks.items():
            p = round(p)
            if at >= live:
                a.append([p, who, sk])
            if at >= window and p < c.get(who, math.inf):
                c[who] = p
        return a, c

    def group(self, t, offers=None):
        """The table's group as of t (sales_fair.run: table_sales, quote_fields, asks_of, the credible low)."""
        g, (a, c) = self.g, offers or self._offers(t)
        rows = [[round(p), who, sk, at] for _, p, who, sk, at, *_ in g.s]
        e = {"s": rows[-20:], "s0": rows[:-20], "ns": g.ns, "nt": g.nt, **F.one_off(self.key)}
        if g.q:
            e.update(q=10 ** g.Q(), nq=g.nq * g.quotes()[1], nqt=g.nqt)
        e["a"] = sorted(a)
        if c:
            p = EF.price(e, None, None, t, min_n=1)
            cl = p and P.credible_low([x for x in c.values() if x <= p["s_med"] * EF.ASK_MAX], p["line0"])
            if cl:
                e["cl"] = round(cl)
        return e

    def price(self, t):
        """equip_feed.price of the group as of t, worked out again only when something it goes by is another than at the last
        look: the medians, or the offers up to their dearer one (over it an offer counts by being there, not by its price:
        pricing.list_fair)."""
        a, c = self._offers(t)
        s, q = self.g.S(), self.g.Q()
        m = 10 ** max(s, q if q is not None else s)
        most = 10 ** s * EF.ASK_MAX
        key = (self.g.v, sorted(p for p, _, _ in a if p <= m), any(m < p <= most for p, _, _ in a), sorted(x for x in c.values() if x <= m * (1 + P.CL_BAND)),
               P.credible_low([x for x in c.values() if m < x <= most], 0) is not None)
        if key != self._key:
            self._key, self._p = key, EF.price(self.group(t, (a, c)), None, None, t)
        return self._p

    def level(self, t, seller_id=None, seller=None):
        if self.g.n < copy_sales_min(t):   # (its fair all the same, from the first sale: the Variants tab's fair line)
            return copy_level(self.price(t) if self.g.n else None, None, t)
        return copy_level(self.price(t), P.low_of(self.lows.lows(self.key, t, seller_id, seller)), t, self.i.get("first_seen_ms"))

    def top(self, t):
        if self.g.n < copy_sales_min(t):
            return 0.0
        if self._top is None:
            s, q = self.g.S(), self.g.Q()
            f = 10 ** P.fair(EF.K, s, self.g.ns, q, self.g.nq, F.own(self.key))
            self._top = P.bid(EF.K, f, P.chance(self.g.ns, self.g.nq, f), fair=f)
        return self._top

    def read(self, t, seller_id, seller, rows):
        for r in rows:
            if not r["sold"] and r["pe"] and r.get("sk"):
                was = self.asks.get(r["sk"])
                if was is None or t >= was[0]:
                    self.asks[r["sk"]] = (t, seller or "", r["pe"])
        self.lows.add_scan(t, seller_id, seller, rows, (self.i["item_id"],))
        self._buys(t, seller_id, seller, rows)

    def ordered(self, t, seller_id, seller, price, sk=None):
        super().ordered(t, seller_id, seller, price)
        if sk in self.asks and self.asks[sk][0] <= t + SLACK:
            del self.asks[sk]
        for at, rid in self.quoted.pop((sk, price), ()):
            if at <= t + SLACK:
                self.g.drop(rid)
                self._top = None


def cut_ends(m):
    """When a new item's cut runs out (-inf: not new)."""
    return (m.i.get("first_seen_ms") or -math.inf) + P.NEW_CUT_END_H * HOUR


def step(m, at, to):
    """The look after the one at `at`: every STEP while something happened lately, hourly as long as the offers read can grow old
    (m.memory) or a new item's cut runs out; then none before `to`: nothing moves the level until the next event."""
    q = at - m.last
    if q < Item.memory:
        n = at + STEP
    elif q < m.memory or at < cut_ends(m):
        n = (at // HOUR + 1) * HOUR
    else:
        n = max(at + STEP, -(-to // STEP) * STEP)
    return SHARE_FROM if at < SHARE_FROM < n else n   # (a look at OWNER_DECISIONS 302's start: a copy under 3 sales takes it then)


def due(m, at):
    """The first moment a look from `at` on can find another level though nothing comes in (the ones before it needn't be made: they
    draw no point): for a copy, one of its offers grown too old to be listed now or for the credible low, or out of the hour's lows, or
    the end of its looks; `at` itself when something came in after the last look (m.seen), while a new item's cut runs down, and for
    any other line."""
    seen = getattr(m, "seen", None)
    if not isinstance(m, Copy) or seen is None or seen < m.last or at < cut_ends(m):
        return at
    ends = [t + w for t, *_ in m.asks.values() for w in (LIVE_H * HOUR, P.KINDS[EF.K]["offers"] * MIN)]
    ends += [o[0] + w * MIN for o in m.lows.by.get(m.key, ()) for _, w in low_offers.WINDOWS]
    return max(at, min([t for t in ends if t >= seen] + [m.last + m.memory]))


def replay(m, events, until, pts=None, at=None):
    """The level of m (an Item or a Copy) over events, in time order, and on until `until`: (points [t, pay, why, on, chance,
    fair] (fair: the blend of then, the Variants tab's fair line), each holding until the next, the moment of the next look). A
    point only where the level or the fair is another one (NEAR). step() says when the level is looked at. pts, at: an
    earlier call's answer, to go on from."""
    pts = [] if pts is None else pts

    def look(to):
        nonlocal at
        while at is not None and at < to:
            v, m.seen = m.level(at), at
            pay, was, f = round(v["pay"]), pts[-1] if pts else None, v.get("fair") and round(v["fair"])
            wf = was[5] if was and len(was) > 5 else None
            if (was is None or was[2] != v["why"] or (pay > 0) != (was[1] > 0) or abs(pay - was[1]) > NEAR * was[1]
                    or (f or wf) and not (f and wf and abs(f - wf) <= NEAR * wf)):
                pts.append([at, pay, v["why"], v["on"] and round(v["on"]), v["chance"] and round(v["chance"], 3), f])
            at = step(m, at, to)

    for e in events:
        t, _, what = e[:3]
        look(t)
        if at is None:
            at = -(-t // STEP) * STEP
        m.last = max(t, getattr(m, "last", t))
        if what == "sale":
            m.sale(t, *e[3:])
        elif what == "quote":
            m.quote(t, *(e[3:] if isinstance(m, Copy) else e[3:5]))
        elif what == "read":
            m.read(t, *e[3:])
        elif what == "moved":
            m.moved(t, e[3])
        elif what == "order" and e[4] is not None:
            m.ordered(t, None, *e[3:])
    look(until)
    return pts, at


def rule_of(k):
    """The numbers of kind k's rule the pages say a level in words with (review/chart.js payWhy): least, least_from: the
    fewest sales bought at all from then on (an equipment copy: 1 from SHARE_FROM, its share of the bid; sales before it)."""
    return dict({x: P.KINDS[k][x] for x in ("cap", "min_profit", "sales", "least")}, line=P.BUY_LINE, window_min=P.OFFERS_MIN,
                least_from=SHARE_FROM if P.KINDS[k]["least"] < P.KINDS[k]["sales"] else None)


def self_check():
    T, K = 1_800_000_000_000, P.KINDS["Etc"]
    info = {"item_id": 4000000, "group": "Etc", "fair_kind": "Etc"}
    ev = [(T + i * HOUR, 0, "sale", 1_000_000.0, "b", None) for i in range(6)]
    li = lambda p, sold=0: {"item_id": 4000000, "price": p, "bundle_size": 1, "sold": sold, "stats": None, "expires_at": None, "listed_quantity": 1, "pe": float(p), "sk": None}   # noqa: E731
    at = lambda h: T + int(h * HOUR)   # noqa: E731
    then = lambda pts, h: [p for p in pts if p[0] <= at(h)][-1]   # noqa: E731
    pts, _ = replay(Item(info), ev, at(5.9))
    assert then(pts, 3.5)[1:3] == [0, "sales"] and then(pts, 5.5)[2] == "cap", pts
    assert all(len(p) == 6 for p in pts) and then(pts, 5.5)[5] == 1_000_000, pts   # (each point's fair: the blend of then)
    n = sum(0.5 ** (i / 24) for i in range(6))
    assert abs(then(pts, 5.5)[1] - K["cap"] * 1e6 * n * 1e6 / (n * 1e6 + P.CHANCE_BAR)) < 2, pts
    # another seller's lone offer at 800,000: the buy line for the hour (under the cap on the cut list price), then the level
    # is back
    reads = [(at(6), 2, "read", 5, "c", [li(800_000)])]
    whole, end = replay(Item(info), ev + reads, at(9))
    assert [then(whole, h)[2] for h in (5.9, 6.2, 6.9, 7.2)] == ["cap", "line", "line", "cap"] and then(whole, 6.2)[1] == round(P.BUY_LINE * 800_000), whole
    # in two goes: the same line
    m = Item(info)
    some, stop = replay(m, ev[:5], at(4.7))
    assert replay(m, ev[5:] + reads, at(9), some, stop) == (whole, end)
    # one today's rules buy is ours at once: it lowers nothing
    pts, _ = replay(Item(info), ev + [(at(6), 2, "read", 5, "c", [li(300_000)])], at(8))
    assert then(pts, 8)[:3] == then(pts, 5.9)[:3] and then(pts, 8)[2] == "cap", pts
    # under the minimum profit: never a buy
    assert replay(Item(info), [(t, o, w, 15_000.0, a, b) for t, o, w, _, a, b in ev], at(6))[0][-1][1:3] == [0, "profit"]
    # a slot's later sale replaces its first
    g = Group()
    for i in range(3):
        g.sale(at(i), 1_000_000.0 + i, "b", None, "1|2|3")
    assert g.n == 1 and abs(g.ns - 1) < 1e-9 and g.s[0][1] == 1_000_002
    # a copy: three identical sales; the level equip_feed.decide_key's. From SHARE_FROM part of the bid with 1 and 2
    # (pricing.sales_share: 1/2 and 3/4); before it nothing under 3
    ck = EF.key_of({"WATK": 7}, 0)
    m = Copy({"item_id": 1, "group": "Equipment", "fair_kind": "Equipment"}, ck)
    pts, _ = replay(m, [(at(i), 0, "sale", 2_000_000.0, f"s{i}", f"{i:010d}") for i in range(3)], at(2.5))
    assert [then(pts, h)[2] for h in (0.5, 1.5, 2.5)] == ["cap 1/2", "cap 3/4", "cap"], pts
    assert abs(then(pts, 0.5)[1] - m.level(at(2.5))["pay"] / 2) > 0 and all(p[5] for p in pts), pts
    tab, pay = {"items": {"1": {ck: m.group(at(2.5))}}}, m.level(at(2.5))["pay"]
    assert EF.decide_key(tab, 1, ck, pay - 1, None, None, at(2.5))[0] and not EF.decide_key(tab, 1, ck, pay + 1, None, None, at(2.5))[0]
    for h in (0.5, 1.5):   # (the level is what the scraper and the server buy at: 1/2, 3/4 of the whole bid)
        m1 = Copy({"item_id": 1, "group": "Equipment", "fair_kind": "Equipment"}, ck)
        replay(m1, [(at(i), 0, "sale", 2_000_000.0, f"s{i}", f"{i:010d}") for i in range(int(h) + 1)], at(h))
        t1, v = {"items": {"1": {ck: m1.group(at(h))}}}, m1.level(at(h))
        ok, _, q = EF.decide_key(t1, 1, ck, v["pay"] - 1, None, None, at(h))
        assert ok and abs(v["pay"] - q["bid_now"]) < 1e-6 and q["share"] == P.sales_share("Equipment", int(h) + 1)
        assert not EF.decide_key(t1, 1, ck, v["pay"] + 1, None, None, at(h))[0]
    b = SHARE_FROM - 3 * HOUR   # (two such sales before the rule: no level under 3, the fair from the first)
    m0 = Copy({"item_id": 1, "group": "Equipment", "fair_kind": "Equipment"}, ck)
    old, _ = replay(m0, [(b + i * HOUR, 0, "sale", 2_000_000.0, f"s{i}", f"{i:010d}") for i in range(2)], SHARE_FROM + HOUR)
    on = lambda u: [p for p in old if p[0] <= u][-1]   # noqa: E731
    assert on(b + 90 * MIN)[1:3] == [0, "sales"] and on(b + 90 * MIN)[5] == 2_000_000 and on(SHARE_FROM - 1)[2] == "sales", old
    assert on(SHARE_FROM)[0] == SHARE_FROM and on(SHARE_FROM)[2] == "cap 3/4", old   # (at its very start, quiet as it is)
    # a held item (the owner's hold list): the line the formula's, as any item's; what we really pay: held_level
    row = {"item_id": 1702048, "group": "NX", "fair": 20e6, "blend": 25e6, "n_sales": 50, "chance": 0.9}
    hv, ov = item_level(row, low=30e6, at_ms=b), item_level(dict(row, item_id=1702049), low=30e6, at_ms=b)
    assert hv["why"] != "held" and (hv["pay"], hv["why"]) == (ov["pay"], ov["why"]), (hv, ov)
    P.take_held({"1702048": {"at": b, "a2": 24e6, "a10": 25e6, "points": 1.5}})   # (4% under its 10-day average, 1.5 points off)
    assert held_level("1702048", 25e6)["why"] == "held" and P.held_rate("1702048", b) and abs(P.held_bid(25e6, "1702048", b) - 0.925 * 24e6) < 1e-3
    P.take_held(None)
    # its numbers: flat at 100, then 12 hours at 80; new offers by seller, one read again within 3 days the same offer, ours none
    ln = [(0, 2.0), (20 * DAY, math.log10(80))]
    at20 = 20 * DAY + 12 * HOUR - 1
    q = sorted([(k * HOUR, offerer(f"s{k}")) for k in range(150)] + [(k * HOUR + 1, offerer(f"S{k}")) for k in range(150)]
               + [(k * HOUR, offerer(trade_items.OUR_SELLERS[0], "a1")) for k in range(150)], key=lambda r: r[0])
    n = held_numbers(q, ln, [(200 * HOUR, 99), (201 * HOUR, 99), (202 * HOUR, 80)], at20)
    assert n == {"at": at20, "a2": 95, "a10": 99, "points": 2.0}, n   # (the third at 0.80 x the fair of then: no point)
    n = held_numbers(q, ln, [(49.5 * HOUR, 99)], at20)   # (100 new offers after it: its point is back)
    assert n["points"] == 0.0 and held_numbers(q, ln, [(99.5 * HOUR, 99)], at20)["points"] == 0.5 and held_numbers(q, [], [], 1) is None, n
    p, cut = held_points(q, [49.5 * HOUR, 99.5 * HOUR], until=120 * HOUR), [x for x in q if x[0] >= 120 * HOUR - SEEN_MS]
    assert round(p, 2) == 1.29 and abs(held_points(cut, [], 120 * HOUR, p) - held_points(q, [49.5 * HOUR, 99.5 * HOUR])) < 1e-9   # (gone on with)
    gp = EF.price({"s": [[44_000_000 + 10_000 * i, f"s{i}", f"{i:010d}", b - i * HOUR] for i in range(6)], "a": [], "w": []}, None, None, b)
    assert copy_level(gp, None, b)["why"] != "held"
    assert copy_level({"n": 0})["why"] == "sales"
    assert copy_level(None)["why"] == "sales" and rule_of("Equipment")["least_from"] == SHARE_FROM and rule_of("NX")["least_from"] is None
    # the one-off glove (fair_formula.SALES_HALF_FIXED): a new line and one saved before it (level_store pickles them)
    # both take its half-life; another copy doesn't
    import pickle
    gk = next(iter(F.SALES_HALF_FIXED))
    glove = Copy({"item_id": int(gk.split("|")[0]), "group": "Equip", "fair_kind": "Equipment"}, gk.split("|", 1)[1])
    assert glove.g.half == F.SALES_HALF_FIXED[gk] and Copy(info, "[[], 5]").g.half is None
    glove.g.half = None   # (as saved before the one-off)
    assert pickle.loads(pickle.dumps(glove)).g.half == F.SALES_HALF_FIXED[gk]
    # a copy's PRICE_MAX: a dearer sale or offer isn't counted, nor one of a line saved before it
    mk = F.MATK_GLOVE
    g = Copy({"item_id": int(mk.split("|")[0]), "group": "Equip", "fair_kind": "Equipment"}, mk.split("|", 1)[1])
    for i, p in enumerate((700_000, 2_500_000, 12_500_000)):
        g.quote(i, i, math.log10(p))
        g.sale(i, p, "a", f"s{i}")
    assert [r[1] for r in g.g.q] == [0, 1] and [r[1] for r in g.g.s] == [700_000, 2_500_000]
    g.g.quote(5, 9, 7.1)
    assert [r[1] for r in pickle.loads(pickle.dumps(g)).g.q] == [0, 1]
    print("buy_level self-check ok")


if __name__ == "__main__":
    self_check()
