"""The lowest offers of the last hour, held in the server's memory: one number for two rules (owner, 2026-12-09: "i am
expecting some sort of build out for each point in time there are 3 more additional metrics which is lowest ask right
now, lowest ask in the last 30min and lowest ask in the last 60min. and we can build off that"; later that day: "lets
remove the 10min, lets just keep 30min and 60min").

  the buy line    central_server.post_orders: an order goes to a buyer only when its price each is at most LINE x the
                  lowest other offer of the last LINE_WINDOW (60) minutes (over_line); none known: bought as now
  the list price  list_rule.py on the selling PCs, through POST /api/lows
  the fair        an item's credible low of the hour (Store.credible; fair_formula.credible_low): the server's feed
                  lists every item at the lower of the formula's fair and it (central_server.feed_cl; owner, 2026-12-10):
                  the stores' list fair; the buyers' bid stays on the formula's fair, the credible low a cap of its own
                  beside it and the line (buy_rule.bid_fair, units_trigger's cap; OWNER_DECISIONS 179)

An offer: an unsold listing (sold 0, a price) of another seller's shop, EVERY read of it (a later read is fresh proof
it still stands; so the count beside a price is offers read: one listing read by two passes counts twice), counted from the moment its scan reaches the server (central_server.ingest: a median ~25 s after it
is read, 99% within ~67 s). Price each and key exactly as the fair's quotes (research/lean/sales_fair.new_quotes): a
star or bullet set its listing's price, anything else price / bundle, none over fair_formula.PRICE_MAX; a non-equipment
item's key str(item id), a regular equipment copy's f"{item id}|{equip_feed.copy_key(stats)}" (identical copies only:
same item, stats and slots left; no slots left read: no key). An expiring copy of an item seen listed without an expiry
is another product: left out.
Left out too: our own stores (trade_items.OUR_SELLERS), and an offer one of our buy orders has taken (take: it is ours
now, not "another offer"): that seller's offers of that key at that price each read up to the order (TAKE_SLACK_MS for
the PC's and the server's clocks and the order's few seconds); one read later stands again (bought in part, or missed).
An expiring copy is left out once the item was seen without an expiry (the last hour at a server start, then every
scan): shortcut: right after a restart one may count until then, which only makes both rules more careful; read the
fair's own list (sales_fair's meta "perm") if that ever shows.
Windows: read in the last 30 and 60 minutes before the moment asked about.

Why in memory and not a job on the database: the star crash of 2026-12-08 came in steps minutes apart (five Steely at
17.0M at 18:26, one at 14.5M at 18:29); the line holds only if the first are known when the next is judged. Counted 5
minutes late, the same line spent 118M more that night (research/offer_filter, 2026-12-08).

Standard library only (equip_feed's copy_key apart); times in ms.

    python low_offers.py      its self-check
"""
import math
import threading
from collections import deque

import fair_formula as F
import trade_items

MIN = 60_000
KEEP_MS = 60 * MIN
WINDOWS = (("30", 30), ("60", 60))   # (name, minutes; owner, 2026-12-09: "lets just keep 30min and 60min")
LINE = 0.875           # the buy line, 12.5% under (owner, 2026-12-10 ~20:30 CST: "lets set it to .125 instead of .2 and 60 min
                       # we'll still keep", decision 176; 20% for an hour that evening, decision 174; 12.5% from 2026-12-09
                       # late, "lets set the discount needed to be at .125"; 15% before: OWNER_DECISIONS 117). No floor: an
                       # order the line refuses keeps its offer in the low, so asks falling in steps under 12.5% walk it
                       # down for the hour (owner, 2026-12-10: "no i like this")
LINE_WINDOW = "60"     # (owner, 2026-12-10: "and extend it to 60min", decision 174, kept by 176; 30 from 2026-12-09, "ok so
                       # lets use plain 30min")
SWEEP_EVERY = 500      # scans between two clean-ups of what has aged out
TAKE_SLACK_MS = 2 * MIN


def price_each(item_id, price, bundle):
    """A listing's price each as the fair's quotes have it, or None (no price, or over the item's PRICE_MAX)."""
    if item_id is None or not price:
        return None
    pe = float(price) if int(item_id) // 10000 in trade_items.RECHARGE else price / (bundle or 1)
    return pe if 0 < pe <= F.PRICE_MAX.get(int(item_id), math.inf) else None


def key_of(item_id, stats=None, equip=False):
    """The key of a listing: str(item id); a regular equipment copy's (equip) item id | copy key, None without one."""
    if not equip:
        return str(int(item_id))
    import equip_feed   # (the PCs' equipment rule: the copy key lives there)
    try:
        ck = equip_feed.copy_key(stats) if stats else None
    except (ValueError, AttributeError, TypeError):   # (stats a PC sent that are no stats: no key, the scan's others kept)
        ck = None
    return None if ck is None else f"{int(item_id)}|{ck}"


def over_line(price, lows, line=LINE):
    """True when the buy line refuses this price each: over line x the lowest other offer of the last LINE_WINDOW minutes.
    lows: Store.lows' answer. No such offer: False (bought as now; owner, 2026-12-09: "buy now, when nothing to compare
    against")."""
    low = lows.get(LINE_WINDOW)
    return bool(low) and price > line * low[0]


def _who(seller_id, seller):
    return (seller_id, (seller or "").lower() or None)


def _same(a, b):
    """The same seller: by the game's account number when both have one, else by name."""
    if a[0] is not None and b[0] is not None:
        return a[0] == b[0]
    return a[1] is not None and a[1] == b[1]


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.by = {}        # key -> deque of (read ms, seller, price each, expiring), in arrival order
        self.taken = {}     # (key, price each) -> [(taken ms, seller)]: offers our buy orders took
        self.sold = {}      # (key, price each) -> [(read ms, seller)]: a seller's listing at that price read sold (credible)
        self.scans = deque()   # the read time of every scan held
        self.perm = set()   # items seen listed without an expiry
        self.ours = {s.lower() for s in trade_items.OUR_SELLERS}
        self._since_sweep = 0

    def add_scan(self, t, seller_id, seller, listings, equip=()):
        """One read of a shop at t: its unsold listings become offers. listings: dicts with item_id, price, bundle_size,
        sold, stats, expires_at, listed_quantity (a scan's rows as the PCs upload them, or the database's); equip: the
        ids of regular equipment. A shop of ours: nothing. Returns how many offers were added."""
        who = _who(seller_id, seller)
        n = 0
        with self.lock:
            for li in listings:
                item = li.get("item_id")
                if item is None:
                    continue
                item = int(item)
                exp = li.get("expires_at") is not None
                if li.get("listed_quantity") is not None and not exp:
                    self.perm.add(item)
                if who[1] in self.ours:
                    continue
                pe = price_each(item, li.get("price"), li.get("bundle_size"))
                key = key_of(item, li.get("stats"), item in equip) if pe is not None else None
                if key is None:
                    continue
                if li.get("sold"):   # (the seller's offer at that price is gone: no credible low from its earlier reads)
                    self.sold.setdefault((key, pe), []).append((t, who))
                    continue
                q = self.by.get(key)
                if q is None:
                    q = self.by[key] = deque()
                q.append((t, who, pe, exp))
                n += 1
            if who[1] not in self.ours:
                self.scans.append(t)
            self._since_sweep += 1
            if self._since_sweep >= SWEEP_EVERY:
                self._sweep(max(self.scans) if self.scans else t)
        return n

    def take(self, t, seller_id, seller, key, price):
        """One of our buy orders took this offer at t: as read until then, it no longer counts as another seller's."""
        with self.lock:
            self.taken.setdefault((key, price), []).append((t, _who(seller_id, seller)))

    def _taken(self, key, pe, who, t):
        return any(t <= tk + TAKE_SLACK_MS and _same(w, who) for tk, w in self.taken.get((key, pe), ()))

    def _lows(self, key, at, ex):
        best = [[None, 0] for _ in WINDOWS]
        q = self.by.get(key)
        if q:
            perm = int(key.split("|", 1)[0]) in self.perm
            for t, who, pe, exp in q:
                if t <= at - KEEP_MS or (exp and perm) or (ex is not None and _same(who, ex)) or self._taken(key, pe, who, t):
                    continue
                for b, (_, w) in zip(best, WINDOWS):
                    if t > at - w * MIN:
                        b[1] += 1
                        if b[0] is None or pe < b[0]:
                            b[0] = pe
        return best

    def lows(self, key, at, seller_id=None, seller=None):
        """{"30": [lowest price each, offers read], "60": ...} of this key as of at; a window without an offer:
        None. seller_id / seller: a seller whose own offers don't count (the order's)."""
        ex = _who(seller_id, seller) if seller_id is not None or seller else None
        with self.lock:
            best = self._lows(key, at, ex)
        return {name: (b if b[1] else None) for (name, _), b in zip(WINDOWS, best)}

    def credible(self, key, at, above, window_min=None):
        """The credible low of this key as of at (fair_formula.credible_low): each other seller's cheapest offer read in
        the last window_min minutes (fair_formula.CL_ITEM_MIN; at most KEEP_MS), not read sold since, not taken by one
        of our orders, an expiring copy of a lasting item left out, over above (our buy limit); None: no such pair."""
        return F.credible_low(self._sellers(key, at, window_min).values(), above)

    def cheapest(self, key, at, above, window_min=None):
        """The cheapest of those offers (credible's) over above, or None (central_server.feed_cl's blend)."""
        return min((p for p in self._sellers(key, at, window_min).values() if p > above), default=None)

    def _sellers(self, key, at, window_min=None):
        """{seller: their cheapest offer of this key} as credible counts them."""
        w = min(window_min or F.CL_ITEM_MIN, KEEP_MS // MIN) * MIN
        best = {}
        with self.lock:
            q = self.by.get(key)
            if not q:
                return best
            perm = int(key.split("|", 1)[0]) in self.perm
            for t, who, pe, exp in q:
                if t <= at - w or t > at or (exp and perm) or self._taken(key, pe, who, t):
                    continue
                if any(ts >= t and _same(ws, who) for ts, ws in self.sold.get((key, pe), ())):
                    continue
                k = who[0] if who[0] is not None else who[1]
                if k not in best or pe < best[k]:
                    best[k] = pe
        return best

    def scans_30(self, at):
        """How many shop reads of the last 30 minutes the store holds: the coverage behind a number."""
        with self.lock:
            return sum(1 for t in self.scans if at - 30 * MIN < t)

    def snapshot(self, at):
        """{key: ((p30, n30), (p60, n60))} of every key with an offer in the 60 minutes (low_history.write's
        shape; a window without one: (None, 0))."""
        out = {}
        with self.lock:
            for key in self.by:
                best = self._lows(key, at, None)
                if best[-1][1]:
                    out[key] = tuple((b[0], b[1]) for b in best)
        return out

    def _sweep(self, now):
        self._since_sweep = 0
        old = now - KEEP_MS
        for key in list(self.by):
            q = deque(e for e in self.by[key] if e[0] > old)
            if q:
                self.by[key] = q
            else:
                del self.by[key]
        for d in (self.taken, self.sold):
            for k in list(d):
                v = [e for e in d[k] if e[0] > old]
                if v:
                    d[k] = v
                else:
                    del d[k]
        self.scans = deque(t for t in self.scans if t > old)

    def size(self):
        """(keys, offers, scans) held now."""
        with self.lock:
            return len(self.by), sum(len(q) for q in self.by.values()), len(self.scans)


if __name__ == "__main__":
    s, T = Store(), 1_800_000_000_000
    s.add_scan(T - 40 * MIN, 1, "A", [{"item_id": 5, "price": 900, "bundle_size": 1, "sold": 0}])
    s.add_scan(T - 20 * MIN, 2, "B", [{"item_id": 5, "price": 2000, "bundle_size": 2, "sold": 0}])
    s.add_scan(T - 5 * MIN, 3, "C", [{"item_id": 5, "price": 1200, "bundle_size": 1, "sold": 0},
                                     {"item_id": 5, "price": 100, "bundle_size": 1, "sold": 1}])
    assert s.lows("5", T) == {"30": [1000.0, 2], "60": [900.0, 3]}, s.lows("5", T)
    assert s.lows("5", T, seller_id=2)["30"] == [1200.0, 1]
    # (the line on the 60 minutes, 900 the lowest of them (A's, 40 minutes old): 0.875 x 900 = 787.5 the most it buys at)
    assert over_line(788, s.lows("5", T)) and not over_line(787.5, s.lows("5", T)) and not over_line(9e9, s.lows("6", T))
    print("ok")
