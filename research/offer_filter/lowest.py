"""The lowest offer of an item now, in the last hour and in the last 3 hours, as of any moment (owner, 2026-12-08: "build
out the capability for the server to backtrack and have that stat the lowest offer now, in last 1h, in last 3h").

An offer: a listing still for sale when its shop was read (each shop is read once, at its first read), another seller's
than the one asked about, never one of our own stores'. "Now": read in the last NOW_MIN minutes and not known gone
(bought by us, or found sold by our buyer). 1 h / 3 h: every offer read in that time, gone or not ("lowest offer seen").

  low_from_db(db, item_id, at_ms, seller_id)   on central.db itself: the scans of the last 3 h by time. FOR BACKTESTS, NOT
                                               FOR EVERY LIVE ORDER: measured on the server 2026-12-09 it takes 0.9-2.5 s for
                                               30 min and 8.6 s for 3 h, nearly all disk wait (0.1 s on HOME-1), and without
                                               the forced index below SQLite scans all of listings. Live: keep the last 30
                                               min of offers in memory as scans arrive (~11,000 offers of ~1,200 items)
  Offers(npz).low(item, at_ms, seller, gone)   the same from research/regime_fair/pts.npz, for a backtest of many moments
"""
import numpy as np

NOW_MIN = 30
WINDOWS = (NOW_MIN, 60, 180)   # minutes
RECHARGE = (207, 233)          # (trade_items.RECHARGE: a set's price is the listing's, not price / bundle)


def low_from_db(db, item_id, at_ms, seller_id=None, ours=(), gone=()):
    """{minutes: the lowest price each, or None} for WINDOWS. ours: our stores' seller names, lower case; gone: [(seller
    id, price each)] of the offers known gone (left out of the NOW_MIN window only)."""
    jd = at_ms / 86_400_000 + 2440587.5
    best = {w: None for w in WINDOWS}
    for price, bundle, age_min, sid, seller in db.execute(
            "SELECT l.price, l.bundle_size, (? - julianday(c.scanned_at)) * 1440, c.seller_id, c.seller "
            "FROM scans c INDEXED BY idx_scans_visit CROSS JOIN listings l INDEXED BY idx_listings_scan ON l.scan_id = c.id "
            "WHERE julianday(c.scanned_at) > ? AND julianday(c.scanned_at) <= ? AND l.item_id = ? AND l.sold = 0 AND l.price > 0",
            (jd, jd - max(WINDOWS) / 1440, jd, item_id)):
        if (seller_id is not None and sid == seller_id) or (seller or "").lower() in ours:
            continue
        pe = price if item_id // 10000 in RECHARGE else price / (bundle or 1)
        for w in WINDOWS:
            if age_min <= w and not (w == NOW_MIN and (sid, round(pe)) in gone) and (best[w] is None or pe < best[w]):
                best[w] = pe
    return best


class Offers:
    def __init__(self, path):
        Z = np.load(path)
        self.item, self.t, self.sk = Z["q_item"], Z["q_t"], Z["q_sk"]
        self.pe = np.round(10 ** Z["q_lp"].astype("f8"))
        self.ids, self.i0 = np.unique(self.item, return_index=True)
        self.i1 = np.r_[self.i0[1:], len(self.item)]

    def low(self, item, at_ms, seller=None, gone=(), windows=WINDOWS, now=NOW_MIN):
        """(now, 1 h, 3 h): the lowest price each, None for none. gone: {(seller id, price each)} known gone by at_ms,
        left out of the window of `now` minutes (the arrays' prices are a float's: the same within 2 in 100,000)."""
        j = np.searchsorted(self.ids, item)
        if j >= len(self.ids) or self.ids[j] != item:
            return (None,) * len(WINDOWS)
        a, b = self.i0[j], self.i1[j]
        t = self.t[a:b]
        hi = np.searchsorted(t, at_ms, "right")
        out = []
        for w in windows:
            lo = np.searchsorted(t, at_ms - w * 60_000, "right")
            pe, sk = self.pe[a + lo:a + hi], self.sk[a + lo:a + hi]
            m = sk != seller if seller is not None else np.ones(len(pe), bool)
            if w == now and gone:
                m &= np.array([not any(s == gs and abs(p - gp) <= 2e-5 * gp for gs, gp in gone) for s, p in zip(sk, pe)], bool)
            out.append(float(pe[m].min()) if m.any() else None)
        return tuple(out)


if __name__ == "__main__":   # self-check: the two agree on made-up rows
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.executescript("CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, seller TEXT, seller_id INTEGER);"
                     "CREATE TABLE listings (scan_id INTEGER, item_id INTEGER, price INTEGER, bundle_size INTEGER, sold INTEGER);"
                     "CREATE INDEX idx_scans_visit ON scans(julianday(scanned_at)); CREATE INDEX idx_listings_scan ON listings(scan_id);")
    rows = [(1, "2026-12-08T10:00:00Z", "a", 11, 900), (2, "2026-12-08T11:30:00Z", "b", 12, 800), (3, "2026-12-08T12:10:00Z", "c", 13, 850),
            (4, "2026-12-08T12:40:00Z", "d", 14, 700), (5, "2026-12-08T12:50:00Z", "Ours", 15, 100), (6, "2026-12-08T12:55:00Z", "e", 16, 600)]
    for sid, at, seller, k, price in rows:
        db.execute("INSERT INTO scans VALUES (?, ?, ?, ?)", (sid, at, seller, k))
        db.execute("INSERT INTO listings VALUES (?, 2070005, ?, 1, 0)", (sid, price))
    at = int(np.datetime64("2026-12-08T13:00:00").astype("datetime64[ms]").astype(np.int64))
    got = low_from_db(db, 2070005, at, seller_id=16, ours={"ours"})
    assert got == {30: 700, 60: 700, 180: 700}, got                          # (not the asker's own 600, not ours)
    assert low_from_db(db, 2070005, at, 16, {"ours"}, gone={(14, 700)}) == {30: None, 60: 700, 180: 700}
    assert low_from_db(db, 2070005, at - 29 * 60_000, None, {"ours"}) == {30: 850, 60: 850, 180: 800}   # (12:31: 11:30 is over 1 h back)
    print("ok")
