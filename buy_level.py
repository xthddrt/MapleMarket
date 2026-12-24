"""OUR BUY LEVEL: the most we'd pay for one of something, now and at every moment of its past, by the rules that buy for
us today (owner, 2026-12-15: "create for me a visualization in the fair and variants tab which indicates our buy level. i
want to be able to actively see what we are buying at at each point in time given our live rules. and see historically
what it would have been as well"). The Fair tab's item, the Variants tab's copy.

No rule lives here: the numbers are pricing.py's (steps 1 to 5) and equip_feed.py's, asked as the buyers ask them.
  item_level     an item now, from its row of the feed (its fair after step 2) and the lowest other offer of the last hour
  copy_level     an equipment copy now, from equip_feed.price's numbers
  feed_row       step 2 on a row of the formula's feed (the server's live feed, central_server.feed_cl, is made with it)
  replay         the past: the sales and offers of the thing in time order (level_store.py reads them), and the level
                 looked at every 10 minutes on what was known then: the sales and quote medians and their N
                 (fair_formula), the other sellers' offers of the hour (low_offers.Store itself; a copy's credible low: the
                 copies read in the last 24 hours, research/lean/sales_fair.asks_of), a new item's cut as of then. An offer
                 today's rules would have bought is taken out of "the others' offers" when it is read, as the server does
                 when it sends an order (low_offers.take), and so is one we did order
A level: {"pay": the most we'd pay each (0: we wouldn't buy), "why": what sets it (WHY; an equipment copy of 1 or 2
identical sales: "cap 1/3", "profit 2/3" and so on, its share of the bid: OWNER_DECISIONS 302), "on": the price it is worked
out on, "chance": the chance it sells, "fair": the blend of then}. An offer is judged beside the OTHER sellers' offers: the level drawn is the one for a
seller with nothing else of it on offer.

Not the past's own rules: what we really paid then went by the rules of that day. Two things are as they are today: whether
we trade the item at all, and the game's item table.

    python buy_level.py     its self-check
Standard library only; times in ms."""
import math
import threading
import time

import equip_feed as EF
import fair_formula as F
import low_offers
import pricing as P
import trade_items

MIN, HOUR, DAY = 60_000, 3_600_000, 86_400_000
WHY = ("cap", "profit", "line", "sales", "never", "held")   # 0.80 x price x chance; the minimum profit; 12.5% under the cheapest
#   other offer of the hour; too few sales known to buy; an item we don't trade; a held one (held_level)
STEP = 15 * MIN    # between two looks at a level back in time (the refresh comes every 15 minutes)
LINE_ON = True     # the buy line's switch, the server's file low_line_on (central_server, level_store: as it is then)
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


def _level(k, list_price, chance, new, fair, bid, low, blend=None, share=1.0, n=None):
    """The level of a bid (pricing.bid's) beside the buy line on low, the lowest other offer of the hour (None: none; the
    line refuses only while its switch is on: LINE_ON). blend: THE fair of then, kept beside it for the charts' fair line.
    share: pricing.sales_share of n sales, the part of the bid paid (an equipment copy of 1 or 2 identical sales: 1/2, 3/4
    since OWNER_DECISIONS 308, 1/3, 2/3 before), its why "cap 1/2" and so on (the share; the pages read the sales count from
    it); the buy line after it, as the server judges an order."""
    on = (P.bid_on(list_price, fair) or 0.0) * new
    why = "cap" if P.KINDS[k]["cap"] * on * chance <= bid + 1e-6 and bid > 0 else "profit"
    if share < 1:
        bid, why = bid * share, f"{why} {P.share_label(share)}"
    if LINE_ON and low and bid > P.BUY_LINE * low:
        bid, why = P.BUY_LINE * low, "line"
    return {"pay": bid, "why": why, "on": on, "chance": chance, "fair": blend}


def held_level(item_id, blend):
    """What we really pay for a held item (the owner's hold list, trade_items.held_key): pricing.held_bid, its share of the
    blend alone: no cap, minimum profit, chance, sales count or buy line (OWNER_DECISIONS 291 to 306; as pricing.units and
    equip_feed.decide_key judge it). why "held", on: the blend. Not the line's (item_level, copy_level: the formula's for
    every item, the 3 held too; owner, 2026-12-21): the pages' note beside it (central_server.held_now)."""
    return {"pay": P.held_bid(blend, item_id), "why": "held", "on": blend, "chance": None, "fair": blend}


def item_level(row, low=None, at_ms=None):
    """The most we'd pay for one of an item (not equipment), from its feed row after step 2 (feed_row) and the lowest other
    offer of the last pricing.OFFERS_MIN minutes: pricing.units' answer, over every price at once. A held one's too, by the
    formula as any item's, never held_level (owner, 2026-12-21: "lets just keep the buy trigger line to be the generalized
    logic we have for all items. which is the formula. so even the held items list will show that line")."""
    p = P.row_price(row, low, at_ms)
    if row.get("n_sales") is not None and row["n_sales"] < P.KINDS[p["kind"]]["sales"]:
        return {"pay": 0.0, "why": "sales", "on": None, "chance": p["chance"]}
    return _level(p["kind"], p["list"], p["chance"], p["new"], row.get("fair"), p["bid"], low, row.get("blend"))


# OWNER_DECISIONS 302's start: an equipment copy of 1 or 2 identical sales by other sellers bought at 1/3 or 2/3 of the bid
# (owner, 2026-12-19: "lets just implement the 1/3 2/3 discount but allowed buy trigger going forward for equipments
# variants"), as the server deployed it. Before it, 3 were needed: a line drawn from an earlier first sale keeps the rule of
# its time there (no level under 3 sales; its fair from the first sale on), no backfill by the new one (owner, 2026-12-15)
SHARE_FROM = 1_797_679_500_000   # 2026-12-19 05:25:00 CST, the deploy


def copy_sales_min(at_ms=None):
    """The identical sales a copy needs to be bought at all at at_ms (None: now): EF.BUY_MIN from SHARE_FROM, IDENT_MIN before."""
    return EF.BUY_MIN if at_ms is None or at_ms >= SHARE_FROM else EF.IDENT_MIN


def copy_level(p, low=None, at_ms=None, first_seen_ms=None, item_id=None, key=None):
    """The most we'd pay for an equipment copy of equip_feed.price's numbers p (None: no identical sale by another seller;
    or fewer than copy_sales_min of then: pay 0, "sales", its fair kept): equip_feed.decide_key's answer, over every price
    at once; 1/3 or 2/3 of the bid with 1 or 2 identical sales (OWNER_DECISIONS 302). item_id, key: the copy's (a held one
    too by the formula, as item_level; owner, 2026-12-21)."""
    at = time.time() * 1000 if at_ms is None else at_ms
    if p is None or p["n"] < copy_sales_min(at):
        return {"pay": 0.0, "why": "sales", "on": None, "chance": None, "fair": p and p.get("blend")}
    p = EF.bid_now(dict(p), first_seen_ms, low, at)
    return _level(EF.K, p["list"], p["chance"], p["new"], p["fair_formula"], p["bid_full"], low, p.get("blend"), p["share"], p["n"])


NEVER = {"pay": 0.0, "why": "never", "on": None, "chance": None}


# ---------- the past ----------
class Group:
    """The sales and quotes of one thing as known so far: each side's median and N (sales_fair's groups and Quotes)."""
    half = None   # (a one-off group's fair_formula.SALES_HALF_FIXED: Copy sets it)

    def __init__(self):
        self.s, self.ns, self.nt = [], 0.0, None     # [log price, price, seller, serial, t, slot, a giveaway]
        self.kind, self.ln = None, None   # (pricing's kind; the giveaways' line as of the last look: pricing.cheap_line, OWNER_DECISIONS 328)
        self.q, self.nq, self.nqt = [], 0.0, None    # [t, listing id, log price]
        self._s = self._q = None
        self.n = self.v = 0   # (v: another number after every change)

    def __setstate__(self, d):
        """A line saved while our own stores' points counted twice (2026-12-24 07:27 CST on, "two"; OWNER_DECISIONS 318, taken back
        by 319): each once again, the quotes' mark of ours gone."""
        two = d.pop("two", 1)
        self.__dict__.update(d)
        if two > 1:
            left = lambda t, u: 0.5 ** (max(0.0, u - t) / F.HALF_MS)   # noqa: E731
            self.ns = max(0.0, self.ns - sum(left(r[4], self.nt) for r in self.s if (r[2] or "").lower() in OURS))
            self.nq = max(0.0, self.nq - sum(left(r[0], self.nqt) for r in self.q if len(r) > 3))
            self.q = [r[:3] for r in self.q]
            self._s = self._q = None

    def ready(self, kind):
        """Its kind; a line saved before the giveaways were told apart: its kept sales marked now (pricing.cheap_marks), as the
        refresh marked its own (sales_fair.mark_cheap)."""
        self.kind = kind
        self.__dict__.setdefault("ln", None)
        if self.s and len(self.s[-1]) < 7:
            marks = P.cheap_marks(kind, [(r[4], r[0]) for r in self.s], [(r[0], r[2]) for r in self.q], self.half)
            self.s = [r[:6] + [m] for r, m in zip(self.s, marks)]

    def line(self):
        """The giveaways' line of now (log; -inf: none)."""
        ln = P.cheap_line(self.kind, self.S(), self.ns, self.Q(), self.nq, self.n) if self.kind and self.s else None
        return -math.inf if ln is None else ln

    def dear(self):
        """(median, N, N's time) of the sales THE fair goes by (sales_fair.relist): None when none kept is a giveaway, or all."""
        rows = [r for r in self.s if not r[6]]
        if not rows or len(rows) == len(self.s):
            return None
        t = rows[-1][4]
        n = max(0.0, self.ns - sum(0.5 ** (max(0.0, self.nt - r[4]) / F.HALF_MS) for r in self.s if r[6]))
        n = max(1.0, n * 2 ** ((self.nt - t) / F.HALF_MS))
        return F.wmedian([r[0] for r in rows], self.half or F.half_n(n, F.SALES)), n, t

    def sale(self, t, price, seller, serial, slot=None):
        """slot: the shop's slot it sold from: a later read's sale of it replaces the kept one (sales_fair.add_sale)."""
        for i in range(len(self.s) - 1, -1, -1) if slot is not None else ():
            if self.s[i][5] == slot:
                self.ns = max(0.0, self.ns - 0.5 ** (max(0.0, self.nt - self.s[i][4]) / F.HALF_MS))
                del self.s[i]
                self.n -= 1
                break
        if self.ln is None:   # (the line as of the last look: the live refresh's, before this run's sales)
            self.ln = self.line()
        i = len(self.s)
        while i and self.s[i - 1][4] > t:   # (at its own time, as sales_fair.add_sale: our ledger's come in late, own_sales.py)
            i -= 1
        self.s.insert(i, [math.log10(price), price, seller, serial, t, slot, math.log10(price) <= self.ln])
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

    def S(self):
        if self._s is None and self.s:
            self._s = F.wmedian([r[0] for r in self.s], self.half or F.half_n(self.ns, F.SALES))
        return self._s

    def Q(self):
        if self._q is None and self.q:
            self._q = F.wmedian([r[2] for r in self.q], F.half_n(self.nq, F.QUOTES))
        return self._q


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
        self.g.kind = info["fair_kind"]
        self.key = str(info["item_id"])
        self._top = None

    def __getstate__(self):   # (no answer worked out by the rules of then: the next ones may be others)
        return {k: v if k not in ("floor", "_top", "_key", "_p") else None for k, v in self.__dict__.items()}

    def __setstate__(self, d):
        self.__dict__.update(d)
        self.g.ready(self.i["fair_kind"])

    def sale(self, t, price, seller, serial, slot=None):
        self.g.sale(t, price, seller, serial, slot)
        self._top = None

    def quote(self, t, rid, lp):
        self.g.quote(t, rid, lp)
        self._top = None

    def row(self, t):
        """The formula's feed row of the item as of t (sales_fair.run's numbers, research/lean/feed.build's row)."""
        g, k = self.g, self.i["fair_kind"]
        s, q = g.S(), g.Q()
        if s is None:
            return None
        ns, nq = F.n_at(g.ns, g.nt, t), F.n_at(g.nq, g.nqt, t)
        f, (ls, ln, lt) = 10 ** P.fair(k, s, ns, q, nq), g.dear() or (s, g.ns, g.nt)   # (the blend without the giveaways)
        blend = max(f, 10 ** P.blend(k, ls, F.n_at(ln, lt, t), q, nq))
        least = self.floor(t) if self.floor else None
        f = max(f, least or 0.0)
        return {"item_id": self.i["item_id"], "group": self.i["group"], "fair": f, "blend": blend, "n_sales": g.n,
                "chance": P.chance(g.ns, g.nq, f), "first_seen_ms": self.i.get("first_seen_ms")}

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
        self.g.ready("Equipment")

    def sale(self, t, price, seller, serial, slot=None):
        super().sale(t, price, seller, serial, slot)
        self.moved(t, serial)

    def moved(self, t, serial):
        """The copy of this serial is no offer of this copy type any more: sold, or seen again with other stats."""
        if serial in self.asks and self.asks[serial][0] <= t:
            del self.asks[serial]

    def quote(self, t, rid, lp, sk=None, price=None):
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
        rows = [[round(p), who, sk, at] + [1] * bool(cheap) for _, p, who, sk, at, _, cheap in g.s]
        e = {"s": rows[-20:], "s0": rows[:-20], "ns": g.ns, "nt": g.nt, **F.half_fixed(self.key)}
        dear = g.dear()
        if dear:
            e.update(nl=dear[1], nlt=dear[2])
        if g.q:
            e.update(q=10 ** g.Q(), nq=g.nq, nqt=g.nqt)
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
        return copy_level(self.price(t), P.low_of(self.lows.lows(self.key, t, seller_id, seller)), t, self.i.get("first_seen_ms"),
                          self.i["item_id"], self.ck)

    def top(self, t):
        if self.g.n < copy_sales_min(t):
            return 0.0
        if self._top is None:
            s, q = self.g.S(), self.g.Q()
            f = 10 ** P.fair(EF.K, s, self.g.ns, q, self.g.nq)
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


def replay(m, events, until, pts=None, at=None):
    """The level of m (an Item or a Copy) over events, in time order, and on until `until`: (points [t, pay, why, on, chance,
    fair] (fair: the blend of then, for the Variants tab's fair line; owner, 2026-12-15), each holding until the next, the
    moment of the next look). A point also where only the fair moved. A look every STEP while something happens and as long as the
    offers read can grow old (m.memory; hourly after the first hour), and while a new item's cut runs out; a point only
    where the level is another one (NEAR). pts, at: an earlier call's answer, to go on from."""
    pts = [] if pts is None else pts
    new = (m.i.get("first_seen_ms") or -math.inf) + P.NEW_CUT_END_H * HOUR

    def look(to):
        nonlocal at
        while at is not None and at < to:
            v, q = m.level(at), at - m.last
            m.g.ln = None   # (the giveaways' line: worked out again at the next sale, as of this look)
            pay, was, f = round(v["pay"]), pts[-1] if pts else None, v.get("fair") and round(v["fair"])
            wf = was[5] if was and len(was) > 5 else None
            if (was is None or was[2] != v["why"] or (pay > 0) != (was[1] > 0) or abs(pay - was[1]) > NEAR * was[1]
                    or (f or wf) and not (f and wf and abs(f - wf) <= NEAR * wf)):
                pts.append([at, pay, v["why"], v["on"] and round(v["on"]), v["chance"] and round(v["chance"], 3), f])
            was_at = at
            if q < Item.memory:
                at += STEP
            elif q < m.memory or at < new:
                at = (at // HOUR + 1) * HOUR
            else:   # (nothing moves it until the next event)
                at = max(at + STEP, -(-to // STEP) * STEP)
            if was_at < SHARE_FROM < at:   # (a look at OWNER_DECISIONS 302's start: a copy under 3 sales takes it then)
                at = SHARE_FROM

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
    # another seller's lone offer at 800,000: the buy line, 0.90 x it = 720,000, for the hour (under the cap on the cut list
    # price at the bar of 250,000: OWNER_DECISIONS 308); then the level is back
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
    # (pricing.sales_share: 1/2 and 3/4 since OWNER_DECISIONS 308, 1/3 and 2/3 by 302 before); before it nothing under 3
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
    b = SHARE_FROM - 3 * HOUR   # (the same three sales before the rule: no level under 3, the fair from the first)
    m0 = Copy({"item_id": 1, "group": "Equipment", "fair_kind": "Equipment"}, ck)
    old, _ = replay(m0, [(b + i * HOUR, 0, "sale", 2_000_000.0, f"s{i}", f"{i:010d}") for i in range(2)], SHARE_FROM + HOUR)
    on = lambda u: [p for p in old if p[0] <= u][-1]   # noqa: E731
    assert on(b + 90 * MIN)[1:3] == [0, "sales"] and on(b + 90 * MIN)[5] == 2_000_000 and on(SHARE_FROM - 1)[2] == "sales", old
    assert on(SHARE_FROM)[0] == SHARE_FROM and on(SHARE_FROM)[2] == "cap 3/4", old   # (at its very start, quiet as it is)
    # a held item (the owner's hold list): the line the formula's, as any item's (owner, 2026-12-21); what we really pay,
    # held_level: its share of the blend alone, no buy line
    row = {"item_id": 1702048, "group": "NX", "fair": 20e6, "blend": 25e6, "n_sales": 50, "chance": 0.9}
    hv, ov = item_level(row, low=30e6, at_ms=b), item_level(dict(row, item_id=1702049), low=30e6, at_ms=b)
    assert hv["why"] != "held" and (hv["pay"], hv["why"]) == (ov["pay"], ov["why"]), (hv, ov)
    assert held_level(1702048, 25e6)["why"] == "held" and abs(held_level(1702048, 25e6)["pay"] - P.held_share(1702048) * 25e6) < 1e-6
    wg = next(iter(trade_items.HOLD_COPIES[1082000]))
    gp = EF.price({"s": [[44_000_000 + 10_000 * i, f"s{i}", f"{i:010d}", b - i * HOUR] for i in range(6)], "a": [], "w": []}, None, None, b)
    gv, go = copy_level(gp, None, b, None, 1082000, wg), copy_level(gp, None, b, None, 1082000, "[[], 0]")
    assert gv["why"] != "held" and (gv["pay"], gv["why"]) == (go["pay"], go["why"]), (gv, go)
    assert copy_level({"n": 0}, None, None, None, 1082000, wg)["why"] == "sales"
    assert copy_level(None)["why"] == "sales" and rule_of("Equipment")["least_from"] == SHARE_FROM and rule_of("NX")["least_from"] is None
    # the one-off glove (fair_formula.SALES_HALF_FIXED): a new line and one saved before it (level_store pickles them)
    # both take its half-life; another copy doesn't
    import pickle
    gk = next(iter(F.SALES_HALF_FIXED))
    glove = Copy({"item_id": int(gk.split("|")[0]), "group": "Equip", "fair_kind": "Equipment"}, gk.split("|", 1)[1])
    assert glove.g.half == F.SALES_HALF_FIXED[gk] and Copy(info, "[[], 5]").g.half is None
    glove.g.half = None   # (as saved before the one-off)
    assert pickle.loads(pickle.dumps(glove)).g.half == F.SALES_HALF_FIXED[gk]
    print("buy_level self-check ok")


if __name__ == "__main__":
    self_check()
