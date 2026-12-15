"""OUR BUY LEVEL: the most we'd pay for one of something, now and at every moment of its past, by the rules that buy for
us today (owner, 2026-12-15: "create for me a visualization in the fair and variants tab which indicates our buy level. i
want to be able to actively see what we are buying at at each point in time given our live rules. and see historically
what it would have been as well"). The Fair tab's item, the Variants tab's copy.

No rule lives here: the numbers are pricing.py's (steps 1 to 5) and equip_feed.py's, asked as the buyers ask them.
  item_level     an item now, from its row of the feed (its fair after step 2) and the lowest other offer of the last hour
  copy_level     an equipment copy now, from equip_feed.price's numbers
  feed_row       step 2 on a row of the formula's feed (the server's live feed, central_server.feed_cl, is made with it)
  history        the past: the sales and offers of the thing read again from the server's database in time order, and the
                 level worked out at each step on what was known then: the sales and quote medians and their N
                 (fair_formula), the other sellers' offers of the hour (low_offers.Store itself; a copy's credible low: the
                 copies read in the last 24 hours, research/lean/sales_fair.asks_of), a new item's cut as of then. An offer
                 today's rules would have bought is taken out of "the others' offers" when it is read, as the server does
                 when it sends an order (low_offers.take), and so is one we did order
A level: {"pay": the most we'd pay each (0: we wouldn't buy), "why": what sets it (WHY), "on": the price it is worked out
on, "chance": the chance it sells}. An offer is judged beside the OTHER sellers' offers: the level drawn is the one for a
seller with nothing else of it on offer.

Not the past's own rules: what we really paid then went by the rules of that day. Two things are as they are today: whether
we trade the item at all, and the game's item table.

    python buy_level.py --db market.db --ops ops.db --state sales_fair.db --feed feed_cl.json KEY DAYS    one history (JSON)
    python buy_level.py                                                                                  its self-check
Run by the server in a process of its own (a busy item is 70,000 offers a week; the orders are answered meanwhile).
Standard library only; times in ms."""
import argparse
import bisect
import json
import math
import os
import sqlite3
import sys
import time

import equip_feed as EF
import fair_formula as F
import low_offers
import pricing as P
import trade_items

MIN, HOUR, DAY = 60_000, 3_600_000, 86_400_000
WHY = ("cap", "profit", "line", "sales", "never")   # 0.80 x price x chance; the minimum profit; 12.5% under the cheapest
#   other offer of the hour; too few sales known to buy; an item we don't trade
WARM_D = 3         # days of offers read before the history's start: its quote N is then within an eighth of the whole one
MOST_D = 60        # the longest history read
POINTS = 1100      # steps in a history, at most
STEPS = (2, 5, 10, 20, 30, 60, 120)   # minutes between two of them
LIVE_H = 6                            # (research/lean/sales_fair.LIVE_H: a copy read this recently is listed now)
COUPON = 2430045   # (research/lean/feed.PALETTE_COUPON: its fair / 5 is the least an NX piece's fair is)
SLACK = low_offers.TAKE_SLACK_MS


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


def _level(k, list_price, chance, new, fair, bid, low):
    """The level of a bid (pricing.bid's) beside the buy line on low, the lowest other offer of the hour (None: none)."""
    on = (P.bid_on(list_price, fair) or 0.0) * new
    why = "cap" if P.KINDS[k]["cap"] * on * chance <= bid + 1e-6 and bid > 0 else "profit"
    if low and bid > P.BUY_LINE * low:
        bid, why = P.BUY_LINE * low, "line"
    return {"pay": bid, "why": why, "on": on, "chance": chance}


def item_level(row, low=None, at_ms=None):
    """The most we'd pay for one of an item (not equipment), from its feed row after step 2 (feed_row) and the lowest other
    offer of the last pricing.OFFERS_MIN minutes: pricing.units' answer, over every price at once."""
    p = P.row_price(row, low, at_ms)
    if row.get("n_sales") is not None and row["n_sales"] < P.KINDS[p["kind"]]["sales"]:
        return {"pay": 0.0, "why": "sales", "on": None, "chance": p["chance"]}
    return _level(p["kind"], p["list"], p["chance"], p["new"], row.get("fair"), p["bid"], low)


def copy_level(p, low=None, at_ms=None, first_seen_ms=None):
    """The most we'd pay for an equipment copy of equip_feed.price's numbers p (None, or under IDENT_MIN identical sales:
    none yet): equip_feed.decide_key's answer, over every price at once."""
    if p is None or p["n"] < EF.IDENT_MIN:
        return {"pay": 0.0, "why": "sales", "on": None, "chance": None}
    p = EF.bid_now(dict(p), first_seen_ms, low, time.time() * 1000 if at_ms is None else at_ms)
    return _level(EF.K, p["list"], p["chance"], p["new"], p["fair_formula"], p["bid_now"], low)


NEVER = {"pay": 0.0, "why": "never", "on": None, "chance": None}


# ---------- the past ----------
class Group:
    """The sales and quotes of one thing as known so far: each side's median and N (sales_fair's groups and Quotes)."""

    def __init__(self):
        self.s, self.ns, self.nt = [], 0.0, None     # [log price, price, seller, serial, t]
        self.q, self.nq, self.nqt = [], 0.0, None    # [t, listing id, log price]
        self._s = self._q = None
        self.n = 0

    def sale(self, t, price, seller, serial):
        self.s.append([math.log10(price), price, seller, serial, t])
        del self.s[:-F.keep(F.SALES)]
        self.n += 1
        self.ns, self.nt = F.add_n(self.ns, self.nt, t)
        self._s = None

    def quote(self, t, rid, lp):
        if F.over_cap(lp, self.S()):
            return
        self.q.append([t, rid, lp])
        del self.q[:-F.keep(F.QUOTES)]
        self.nq, self.nqt = F.add_n(self.nq, self.nqt, t)
        self._q = None

    def drop(self, rid):
        """A quote out again: an offer we took is no seller's price any more (sales_fair.Quotes.drop)."""
        for i, (t, r, _) in enumerate(self.q):
            if r == rid:
                del self.q[i]
                self.nq = max(0.0, self.nq - 0.5 ** (max(0.0, self.nqt - t) / F.HALF_MS)) if self.q else 0.0
                self.nqt, self._q = self.nqt if self.q else None, None
                return

    def S(self):
        if self._s is None and self.s:
            self._s = F.wmedian([r[0] for r in self.s], F.half_n(self.ns, F.SALES))
        return self._s

    def Q(self):
        if self._q is None and self.q:
            self._q = F.wmedian([r[2] for r in self.q], F.half_n(self.nq, F.QUOTES))
        return self._q


class Item:
    """One item's level as of any moment, asked in time order. info: {"item_id", "group" (trade_items.item_group's),
    "fair_kind" (pricing.fair_kind's), "first_seen_ms"}; floor: at ms -> the least fair of an NX piece, or None."""

    def __init__(self, info, floor=None):
        self.i, self.g, self.lows, self.floor = info, Group(), low_offers.Store(), floor
        self.key = str(info["item_id"])
        self._top = None

    def sale(self, t, price, seller, serial):
        self.g.sale(t, price, seller, serial)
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
        f, blend = 10 ** P.fair(k, s, ns, q, nq), 10 ** P.blend(k, s, ns, q, nq)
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
        if (seller or "").lower() in self.lows.ours:
            return
        for r in rows:
            if r["sold"] or not r["pe"] or r["pe"] > self.top(t):
                continue
            if r["pe"] <= self.level(t, seller_id, seller)["pay"]:
                self.ordered(t, seller_id, seller, r["pe"], r.get("sk"))

    def ordered(self, t, seller_id, seller, price, sk=None):
        self.lows.take(t, seller_id, seller, self.key, price)


class Copy(Item):
    """The same for an equipment copy (an item, its stats and slots left): the buyers' table's group as of t."""

    def __init__(self, info, ck):
        super().__init__(info)
        self.ck, self.key = ck, f"{info['item_id']}|{ck}"
        self.asks = {}       # serial -> (t, seller, price): each copy's latest unsold listing (sales_fair's ask table)
        self.quoted = {}     # (serial, price) -> [(t, listing id)]

    def sale(self, t, price, seller, serial):
        super().sale(t, price, seller, serial)
        self.moved(t, serial)

    def moved(self, t, serial):
        """The copy of this serial is no offer of this copy type any more: sold, or seen again with other stats."""
        if serial in self.asks and self.asks[serial][0] <= t:
            del self.asks[serial]

    def quote(self, t, rid, lp, sk=None, price=None):
        super().quote(t, rid, lp)
        if sk:
            self.quoted.setdefault((sk, price), []).append((t, rid))

    def group(self, t):
        """The table's group as of t (sales_fair.run: table_sales, quote_fields, asks_of, the credible low)."""
        g = self.g
        rows = [[round(p), who, sk, at] for _, p, who, sk, at in g.s]
        e = {"s": rows[-20:], "s0": rows[:-20], "ns": g.ns, "nt": g.nt}
        if g.q:
            e.update(q=10 ** g.Q(), nq=g.nq, nqt=g.nqt)
        a, c = [], {}
        for sk, (at, who, p) in self.asks.items():
            if at >= t - LIVE_H * HOUR:
                a.append([round(p), who, sk])
            if at >= t - P.KINDS[EF.K]["offers"] * MIN and who not in trade_items.OUR_SELLERS:
                c[who] = min(round(p), c.get(who, math.inf))
        e["a"] = sorted(a)
        if c:
            p = EF.price(e, None, None, t, min_n=1)
            cl = p and P.credible_low([x for x in c.values() if x <= p["s_med"] * EF.ASK_MAX], p["line0"])
            if cl:
                e["cl"] = round(cl)
        return e

    def level(self, t, seller_id=None, seller=None):
        if self.g.n < EF.IDENT_MIN:
            return copy_level(None)
        return copy_level(EF.price(self.group(t), None, None, t), P.low_of(self.lows.lows(self.key, t, seller_id, seller)),
                          t, self.i.get("first_seen_ms"))

    def top(self, t):
        if self.g.n < EF.IDENT_MIN:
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


def _ms(jd):
    return None if jd is None else int(round((jd - 2440587.5) * DAY))


def _jd(ms):
    return ms / DAY + 2440587.5


SALES = """SELECT x.item_id, x.unit_price, x.bundle_size, x.quantity, julianday(x.seen_at), c.seller, c.seller_id, c.shop_id, l.position,
 l.serial, l.stats, l.expires_at, x.id FROM sales x JOIN scans c ON c.id = x.scan_id LEFT JOIN listings l ON l.id = x.listing_id
 WHERE x.item_name = ? ORDER BY x.id"""
LISTINGS = """SELECT l.id, l.scan_id, l.item_id, l.price, l.bundle_size, l.sold, l.stats, l.expires_at, l.listed_quantity,
 l.serial, julianday(c.scanned_at), c.seller, c.seller_id, c.shop_id FROM listings l CROSS JOIN scans c ON c.id = l.scan_id
 WHERE l.item_name = ? AND l.id >= ?"""


def _ids(db, iid):
    """(the item's name, every id whose sales and quotes count for it: the NX ids of one name, category and period,
    research/lean/sales_fair.same_item)."""
    name, cat, cash, days = db.execute("SELECT name, category, is_cash, nx_period_days FROM game_items WHERE item_id = ?",
                                       (iid,)).fetchone()
    if not cash:
        return name, {iid}
    return name, {iid} | {int(i) for (i,) in db.execute(
        "SELECT item_id FROM game_items WHERE is_cash = 1 AND name = ? AND category IS ? AND nx_period_days IS ?", (name, cat, days))}


def load(db, st, iid, ck, since, until):
    """The events of an item (ck None) or of a copy from the database, in time order: every sale ever up to `until`, the
    offers read from `since` on, and the quotes the refresh's state still has from before them. [(t, order, what, ...)]."""
    name, ids = _ids(db, iid)
    perm = set(json.loads((st.execute("SELECT v FROM meta WHERE k = 'perm'").fetchone() or ("[]",))[0])) if st else set()
    keyed = {}

    def mine(item, stats, exp):
        if item not in ids or (exp is not None and item in perm):
            return False
        if ck is None:
            return True
        if stats not in keyed:
            keyed[stats] = EF.copy_key(stats) if stats else None
        return keyed[stats] == ck

    out, slots = [], {}
    other, copies = [], set()   # (a copy seen again as another one, scrolled since, or sold as that: (when, serial); the
    #                             serials seen as this one)
    for item, price, bundle, qty, jd, seller, sid, shop, pos, serial, stats, exp, rid in db.execute(SALES, (name,)):
        t = _ms(jd)
        if price is None or qty is None or t is None or t > until:
            continue
        if not mine(item, stats, exp):
            if ck is not None and serial and t >= since:
                other.append((t, EF.serial_key(serial)))
            continue
        pe = low_offers.price_each(item, price, bundle)
        if pe is None:
            continue
        # (the same slot read again: its later sale replaces the first; a sale without its slot stands alone)
        slots[(sid, shop, pos) if None not in (sid, shop, pos) else rid] = (t, 1, "sale", pe, seller, EF.serial_key(serial))
    out += slots.values()
    # the first listing of the first scan read since then (ids go up with the uploads: research/lean/sales_fair.update_asks)
    scan = db.execute("SELECT MIN(id) FROM (SELECT id FROM scans WHERE julianday(scanned_at) >= ? ORDER BY julianday(scanned_at) "
                      "LIMIT 200)", (_jd(since),)).fetchone()[0]
    first = scan and db.execute("SELECT MIN(id) FROM listings WHERE scan_id = (SELECT MIN(scan_id) FROM listings WHERE "
                                "scan_id >= ?)", (scan,)).fetchone()[0]
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    reads, opened, oldest = {}, {}, until
    for rid, sc, item, price, bundle, sold, stats, exp, listed, serial, jd, seller, sid, shop in (
            db.execute(LISTINGS, (name, first)) if first else ()):
        t = _ms(jd)
        if t is None or not since <= t <= until:
            continue
        sk = EF.serial_key(serial) if ck is not None else None
        if not mine(item, stats, exp):
            if sk in copies and not sold:
                other.append((t, sk))
            continue
        pe = low_offers.price_each(item, price, bundle)
        copies.add(sk)
        reads.setdefault(sc, (t, sid, seller, []))[3].append(
            {"item_id": iid if ck is None else item, "price": price, "bundle_size": bundle, "sold": sold, "stats": stats if ck is not None else None,
             "expires_at": exp, "listed_quantity": listed, "pe": pe, "sk": sk, "same": item == iid})
        oldest = min(oldest, t)
        if sold or pe is None or (seller or "").lower() in ours:
            continue
        if sid is not None and shop is not None:   # (a quote: the first read of the shop's opening only)
            if (sid, shop) not in opened:
                opened[(sid, shop)] = db.execute("SELECT MIN(id) FROM scans WHERE seller_id = ? AND shop_id = ?", (sid, shop)).fetchone()[0]
            if opened[(sid, shop)] != sc:
                continue
        out.append((t, 0, "quote", rid, math.log10(pe), sk, pe))
    for t, sid, seller, rows in reads.values():
        rows = [r for r in rows if r["same"]]   # (the hour's offers go by the id; the two medians by the item)
        if rows:
            out.append((t, 2, "read", sid, seller, rows))
    if st:
        r = st.execute("SELECT pts FROM quote WHERE key = ?", (f"{iid}|{ck}" if ck is not None else str(iid),)).fetchone()
        have = {e[3] for e in out if e[2] == "quote"}
        out += [(t, 0, "quote", rid, lp, None, None) for t, rid, lp in (json.loads(r[0]) if r else ())
                if rid not in have and t < oldest]
    out += [(t, 2, "moved", sk) for t, sk in other if sk in copies]
    out.sort(key=lambda e: (e[0], e[1]))
    return out


def orders(ops, iid, since):
    """Our buy orders of the item: [(t, 3, "order", seller, price each, serial)]."""
    if not ops:
        return []
    try:
        rows = ops.execute("SELECT julianday(created_at), seller, price, bundle_size, serial FROM buy_orders WHERE item_id = ?", (iid,)).fetchall()
    except sqlite3.Error:
        return []
    return [(_ms(jd), 3, "order", seller, low_offers.price_each(iid, price, bundle), EF.serial_key(serial))
            for jd, seller, price, bundle, serial in rows if jd is not None and _ms(jd) >= since]


def replay(m, events, times):
    """The level of m (an Item or a Copy) at each of times (ascending): [[t, pay, why, on, chance]], a point only where it
    changed since the last one (the level holds between them), the last time always one."""
    out, i = [], 0

    def point(t):
        v = m.level(t)
        r = [t, round(v["pay"]), v["why"], v["on"] and round(v["on"]), v["chance"] and round(v["chance"], 3)]
        if not out or out[-1][1:3] != r[1:3] or t == times[-1]:
            out.append(r)

    for e in events:
        while i < len(times) and times[i] < e[0]:
            point(times[i])
            i += 1
        t, _, what = e[:3]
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
    for t in times[i:]:
        point(t)
    return out


def step_ms(span_ms):
    return next((s for s in STEPS if span_ms / MIN / s <= POINTS), STEPS[-1]) * MIN


def grid(since, until):
    """The moments a history is worked out at: whole steps from since on, and until itself."""
    step = step_ms(until - since)
    return list(range(-(-since // step) * step, until, step)) + [until]


def floor_line(db, st, since, until, cache=None):
    """at ms -> the least fair of an NX piece then, the palette coupon's fair by step 1 / 5 (research/lean/feed.nx_floor).
    cache: a file that keeps the line for 15 minutes (the coupon is 3,500 offers a day, and every NX piece asks for it)."""
    got = None
    try:
        if cache and time.time() - os.path.getmtime(cache) < 900:
            got = json.load(open(cache, encoding="utf-8"))
            got = got if got["since"] <= since and got["until"] >= until - 1800_000 else None
    except (OSError, ValueError, KeyError):
        got = None
    if got is None:
        _, cat, cash = db.execute("SELECT name, category, is_cash FROM game_items WHERE item_id = ?", (COUPON,)).fetchone() or (None, None, None)
        m, line, times = Item({"item_id": COUPON, "group": "NX", "fair_kind": P.fair_kind(COUPON, cat, cash)}), [], grid(since, until)
        i = 0
        for e in load(db, st, COUPON, None, since - WARM_D * DAY, until):
            while i < len(times) and times[i] < e[0]:
                r = m.row(times[i])
                line.append([times[i], r and r["fair"] / 5])
                i += 1
            if e[2] == "sale":
                m.sale(e[0], *e[3:])
            elif e[2] == "quote":
                m.quote(e[0], *e[3:5])
        line += [[t, (m.row(t) or {"fair": 0})["fair"] / 5] for t in times[i:]]
        got = {"since": since, "until": until, "line": line}
        if cache:
            tmp = f"{cache}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(got, fh)
            os.replace(tmp, cache)
    ts = [t for t, _ in got["line"]]
    return lambda t: got["line"][max(0, bisect.bisect_right(ts, t) - 1)][1] if ts else None


def typical(st, iid):
    """The copy key of an equipment item's most-sold variant (the Fair tab's line is that copy's price), or None."""
    r = st and st.execute("SELECT g FROM grp WHERE key = ?", (str(iid),)).fetchone()
    top = json.loads(r[0]).get("top") if r else None
    return top[0] if top else None


def never(db, iid, equip):
    """True for something we don't buy at all (trade_items.buy_ids and the NX tooltips; an equipment item's own list)."""
    if equip:
        return iid in EF.excluded()
    if iid not in trade_items.buy_ids(db):
        return True
    try:
        return bool(db.execute("SELECT MAX(untradable) FROM nx_trade_reads WHERE item_id = ?", (iid,)).fetchone()[0])
    except sqlite3.Error:
        return False


def history(db, st, ops, key, days=None, until=None, row=None, cache=None):
    """{"key", "ck" (the copy's, for an equipment item's bare id its most-sold variant's), "since", "until", "step_ms",
    "pts": replay's, "rule": rule_of's} of an item's id or a copy's "id|copy key" over the last days (None: all there is, at most MOST_D).
    row: the item's row of the live feed (its group and its first sale if it is new)."""
    until = int(time.time() * 1000) if until is None else int(until)
    iid, _, ck = str(key).partition("|")
    iid, ck = int(iid), ck or None
    g = db.execute("SELECT category, is_cash FROM game_items WHERE item_id = ?", (iid,)).fetchone()
    if g is None:
        return None
    equip = g[0] == "Equip" and not g[1]
    if equip and ck is None:
        ck = typical(st, iid)
    if not equip:
        ck = None
    out = {"key": key, "ck": ck, "until": until, "pts": []}
    if never(db, iid, equip) or (equip and ck is None):
        return dict(out, since=until, step_ms=0, pts=[[until, 0, "never", None, None]])
    start = db.execute("SELECT MIN(julianday(seen_at)) FROM sales WHERE item_name = ?", (_ids(db, iid)[0],)).fetchone()[0]
    since = max(until - int(min(days or MOST_D, MOST_D) * DAY), _ms(start) or until - DAY)
    info = {"item_id": iid, "group": trade_items.item_group(iid, *g), "fair_kind": P.fair_kind(iid, *g),
            "first_seen_ms": (row or {}).get("first_seen_ms")}
    times = grid(since, until)
    out.update(since=since, step_ms=step_ms(until - since), rule=rule_of(P.kind(info["group"])))
    if equip:
        m = Copy(info, ck)
    else:
        piece = P.fair_kind(*((iid,) + g)) == "NX" and iid // 10000 not in trade_items.RECHARGE and iid != COUPON
        m = Item(info, floor_line(db, st, since, until, cache) if piece and g[1] else None)
        if P.KINDS[info["fair_kind"]]["fair"] == "lower" and _too_cheap(db, st, iid, info, since, until):
            return dict(out, pts=[[since, 0, "profit", None, None], [until, 0, "profit", None, None]])
    out["pts"] = replay(m, sorted(load(db, st, iid, ck, since - WARM_D * DAY, until) + orders(ops, iid, since - DAY),
                                  key=lambda e: (e[0], e[1])), times)
    return out


def rule_of(k):
    """The numbers of kind k's rule the pages say a level in words with (review/chart.js payWhy)."""
    return dict({x: P.KINDS[k][x] for x in ("cap", "min_profit", "sales")}, line=P.BUY_LINE, window_min=P.OFFERS_MIN)


def _too_cheap(db, st, iid, info, since, until):
    """True when even the item's dearest sales median since then leaves no bid (pricing.bid is 0 under the minimum
    profit): its offers needn't be read. The cheap potions have the most of them."""
    m, best = Item(info), 0.0
    for e in load(db, st, iid, None, until + 1, until):   # (the sales alone)
        if e[2] == "sale":
            m.sale(e[0], *e[3:])
            if e[0] >= since - WARM_D * DAY:
                best = max(best, 10 ** m.g.S())
    if m.g.s:
        best = max(best, 10 ** m.g.S())
    return P.bid(P.kind(info["group"]), best) <= 0


def self_check():
    T, K = 1_800_000_000_000, P.KINDS["Etc"]
    info = {"item_id": 4000000, "group": "Etc", "fair_kind": "Etc"}
    ev = [(T + i * HOUR, 1, "sale", 1_000_000.0, "b", None) for i in range(6)]
    li = lambda p, sold=0: {"item_id": 4000000, "price": p, "bundle_size": 1, "sold": sold, "stats": None, "expires_at": None, "listed_quantity": 1, "pe": float(p), "sk": None}   # noqa: E731
    at = lambda h: T + int(h * HOUR)   # noqa: E731
    pts = replay(Item(info), ev, [at(3.5), at(5.5)])
    assert pts[0][1:3] == [0, "sales"] and pts[1][2] == "cap", pts
    n = sum(0.5 ** (i / 24) for i in range(6))
    assert abs(pts[1][1] - K["cap"] * 1e6 * n * 1e6 / (n * 1e6 + P.CHANCE_BAR)) < 2, pts
    # another seller's lone offer at 800,000: the buy line, 700,000, for the hour; then the level is back
    reads = [(at(6), 2, "read", 5, "c", [li(800_000)])]
    pts = replay(Item(info), ev + reads, [at(5.9), at(6.1), at(6.9), at(7.1)])
    assert [p[2] for p in pts] == ["cap", "line", "cap", "cap"][:len(pts)] and pts[1][1] == 700_000, pts
    # one today's rules buy is ours at once: it lowers nothing
    pts = replay(Item(info), ev + [(at(6), 2, "read", 5, "c", [li(300_000)])], [at(5.9), at(6.1)])
    assert pts[-1][1] == pts[0][1] and pts[-1][2] == "cap", pts
    # under the minimum profit: never a buy
    assert replay(Item(info), [(t, o, w, 15_000.0, a, b) for t, o, w, _, a, b in ev], [at(6)])[0][1:3] == [0, "profit"]
    # a copy: three identical sales; the level equip_feed.decide_key's
    ck = EF.key_of({"WATK": 7}, 0)
    m = Copy({"item_id": 1, "group": "Equipment", "fair_kind": "Equipment"}, ck)
    ce = [(at(i), 1, "sale", 2_000_000.0, f"s{i}", f"{i:010d}") for i in range(3)]
    pts = replay(m, ce, [at(1.5), at(2.5)])
    assert pts[0][2] == "sales" and pts[1][2] == "cap", pts
    g = m.group(at(2.5))
    tab = {"items": {"1": {ck: g}}}
    assert EF.decide_key(tab, 1, ck, pts[1][1] - 1, None, None, at(2.5))[0] and not EF.decide_key(tab, 1, ck, pts[1][1] + 1, None, None, at(2.5))[0]
    assert (step_ms(DAY), step_ms(7 * DAY), step_ms(35 * DAY)) == (2 * MIN, 10 * MIN, 60 * MIN)
    print("buy_level self-check ok")


def main():
    a = argparse.ArgumentParser()
    for x in ("db", "ops", "state", "feed", "cache"):
        a.add_argument("--" + x)
    a.add_argument("key")
    a.add_argument("days", nargs="?", type=float)
    a = a.parse_args()
    ro = lambda p: sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=30) if p and os.path.exists(p) else None   # noqa: E731
    row = None
    if a.feed:
        iid = int(a.key.partition("|")[0])
        with open(a.feed, encoding="utf-8") as fh:
            row = next((r for r in json.load(fh)["items"] if r.get("item_id") == iid), None)
    json.dump(history(ro(a.db), ro(a.state), ro(a.ops), a.key, a.days, row=row, cache=a.cache), sys.stdout, separators=(",", ":"))


if __name__ == "__main__":
    main() if len(sys.argv) > 1 else self_check()
