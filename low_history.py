"""The lowest other offers over time: a snapshot of the server's low_offers.Store every 10 minutes, in a small SQLite
file beside ops.db (owner, 2026-12-09: "i am expecting some sort of build out for each point in time there are 3 more
additional metrics which is lowest ask right now, lowest ask in the last 30min and lowest ask in the last 60min. and we
can build off that"; later that day: "lets remove the 10min, lets just keep 30min and 60min").

    h = low_history.open(path)                 once, in the thread that writes (central_server.lows_loop)
    low_history.write(h, at_s, lows)           lows: low_offers.Store.snapshot's {key: ((p30, n30), (p60, n60))} of
                                               every key with an offer in the 60 minutes; returns the rows written
  from any thread or process (each call its own read-only connection):
    low_history.at(path, key, t_s)             (the snapshot's time, p30, n30, p60, n60) as of t_s; None: no snapshot
                                               in the 20 minutes before it (the server was down, or not yet built)
    low_history.read(path, key, since_s=0)     [(t s, p30, n30, p60, n60)]: the key's rows, oldest first
    low_history.ticks(path, since_s=0)         [(t s, keys with an offer, rows written)]: every snapshot taken

p30 / p60: the lowest other offer's price each among the shop reads of the last 30 and 60 minutes;
n30 / n60: how many offers were read in them, our own stores' too since 2026-12-15 (an offer read by two passes in the window counts
twice: offers read, not distinct offers); no offer: (None, 0).

What is kept: a row only when a key's numbers changed since its last row, one closing row (no price, 0 offers) when its
last offer leaves the 60 minutes, and a row again after REWRITE_S unchanged, so a key's numbers at any time are its
latest row at or before it and no row older than a day has to be read. Every snapshot's time is a row in `tick`: a
stretch without ticks is the server down, never "nothing changed". A start reads each key's last row back, so the
first snapshot after it writes only what changed while the server was away (and closes what left).
Kept: an item's rows 30 days, an equipment copy's (key "item id|copy key") 7 days, the ticks 30 days. Measured on two
days of the server's scans (2026-12-07/08, every read, with the 10-minute number still in): items about 100,000 rows
and 2.7 MB a day, equipment copies about 400,000 rows and 11 MB a day: about 160 MB once full; without the 10-minute
number, the one that changed most often, it is less. The keys (an equipment copy's is ~50 characters) are in
their own table, a row holds the key's number.

Standard library only.

    python low_history.py      its self-check
"""
import os
import sqlite3
import tempfile
import urllib.parse

DAY = 86_400
STEP_S = 600               # the server's time between snapshots (central_server.LOW_HISTORY_S); `at` trusts one 2 x this old
KEEP_ITEM_S = 30 * DAY
KEEP_EQUIP_S = 7 * DAY
REWRITE_S = DAY            # numbers standing unchanged this long are written again: the keep times never cut a live key's row
PRUNE_EVERY_S = DAY
SCHEMA = """
CREATE TABLE IF NOT EXISTS k (id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, equip INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS low (k INTEGER NOT NULL, t INTEGER NOT NULL, p30, n30 INTEGER, p60, n60 INTEGER,
                                PRIMARY KEY (k, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tick (t INTEGER PRIMARY KEY, keys INTEGER NOT NULL, rows INTEGER NOT NULL);
"""
GONE = (None, 0, None, 0)
COLS = "p30, n30, p60, n60"


class History:
    """The writer's handle: its connection, the keys' numbers, and each live key's numbers as last written."""

    def __init__(self, path):
        self.path = path
        self.db = sqlite3.connect(path, timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")      # (a reader never waits for the writer, nor the writer for one)
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self.ids = dict(self.db.execute("SELECT key, id FROM k"))
        self.next_id = max(self.ids.values(), default=0) + 1
        by_id = {i: key for key, i in self.ids.items()}
        self.last = {}        # key -> (its numbers as last written, when): the keys with an offer at the last snapshot
        # (each key's latest row: SQLite gives the other columns of the row MAX(t) came from)
        for k, t, *f in self.db.execute(f"SELECT k, MAX(t), {COLS} FROM low GROUP BY k"):
            if tuple(f) != GONE and k in by_id:
                self.last[by_id[k]] = (tuple(f), t)
        self.pruned = None    # when old rows were last dropped (s)

    def close(self):
        self.db.close()


def open(path):   # noqa: A001  (the module's own open, as sqlite3.connect is one)
    """The history at path, made if not there. Use it in the thread that opened it."""
    return History(path)


def _flat(v):
    """((p30, n30), (p60, n60)) -> (p30, n30, p60, n60), a price each as it is (a whole number of mesos is kept as
    one, a stack's price each with its fraction), no offers as (None, 0). Anything but two pairs: ValueError (a store
    with other windows than this file's columns)."""
    if len(v) != 2:
        raise ValueError(f"a snapshot of {len(v)} windows, not the 30 and 60 minutes")
    out = []
    for p, n in v:
        out += [None, 0] if not n or p is None else [int(p) if float(p).is_integer() else round(float(p), 4), int(n)]
    return tuple(out)


def write(h, at_s, lows):
    """This moment's snapshot: a row for every key whose numbers changed since its last row (or stood REWRITE_S), a
    closing row for every key that had numbers and has none now, and the snapshot's tick. Returns how many rows were
    written. All or nothing: an error leaves the file and h as they were before the call."""
    t = int(at_s)
    rows, new_keys, upd, new_ids, live = [], [], {}, {}, 0
    next_id = h.next_id
    for key, v in lows.items():
        f = _flat(v)
        if f == GONE:
            continue
        live += 1
        was = h.last.get(key)
        if was is not None and was[0] == f and t - was[1] < REWRITE_S:
            continue
        i = h.ids.get(key)
        if i is None:
            i = new_ids[key] = next_id
            next_id += 1
            new_keys.append((i, key, 1 if "|" in key else 0))
        rows.append((i, t) + f)
        upd[key] = (f, t)
    left = [key for key in h.last if key not in lows or _flat(lows[key]) == GONE]
    rows += [(h.ids[key], t) + GONE for key in left]
    with h.db:
        h.db.executemany("INSERT INTO k VALUES (?, ?, ?)", new_keys)
        h.db.executemany("INSERT OR REPLACE INTO low VALUES (?, ?, ?, ?, ?, ?)", rows)
        h.db.execute("INSERT OR REPLACE INTO tick VALUES (?, ?, ?)", (t, live, len(rows)))
    h.ids.update(new_ids)
    h.next_id = next_id
    h.last.update(upd)
    for key in left:
        del h.last[key]
    if h.pruned is None or t - h.pruned >= PRUNE_EVERY_S:
        _prune(h, t)
    return len(rows)


def _prune(h, t):
    """Rows past their keep time dropped (an item's 30 days, an equipment copy's 7; the ticks 30), then the keys left
    without a row (never one with an offer now: its latest row is under REWRITE_S old)."""
    with h.db:
        h.db.execute("DELETE FROM low WHERE t < ?", (t - KEEP_ITEM_S,))
        h.db.execute("DELETE FROM low WHERE t < ? AND k IN (SELECT id FROM k WHERE equip = 1)", (t - KEEP_EQUIP_S,))
        h.db.execute("DELETE FROM tick WHERE t < ?", (t - KEEP_ITEM_S,))
        live = {h.ids[key] for key in h.last}
        dead = [i for (i,) in h.db.execute("SELECT id FROM k WHERE NOT EXISTS (SELECT 1 FROM low WHERE low.k = k.id)")
                if i not in live]
        h.db.executemany("DELETE FROM k WHERE id = ?", [(i,) for i in dead])
    gone = set(dead)
    h.ids = {key: i for key, i in h.ids.items() if i not in gone}
    h.pruned = t


def _ro(path):
    return sqlite3.connect("file:" + urllib.parse.quote(os.path.abspath(path)) + "?mode=ro", uri=True, timeout=30)


def read(path, key, since_s=0):
    """[(t s, p30, n30, p60, n60)] of this key from since_s on, oldest first ([]: no such key, or no file)."""
    if not os.path.exists(path):
        return []
    db = _ro(path)
    try:
        return db.execute(f"SELECT l.t, {COLS} FROM low l JOIN k ON k.id = l.k WHERE k.key = ? AND l.t >= ? ORDER BY l.t",
                          (key, int(since_s))).fetchall()
    finally:
        db.close()


def ticks(path, since_s=0):
    """[(t s, keys with an offer, rows written)] of every snapshot from since_s on, oldest first."""
    if not os.path.exists(path):
        return []
    db = _ro(path)
    try:
        return db.execute("SELECT t, keys, rows FROM tick WHERE t >= ? ORDER BY t", (int(since_s),)).fetchall()
    finally:
        db.close()


def at(path, key, t_s, max_age_s=2 * STEP_S):
    """The key's numbers as of t_s: (the snapshot's time, p30, n30, p60, n60) from the latest snapshot at or
    before t_s (no offer then: no prices, 0 offers). None: no snapshot in the max_age_s before t_s (the server was
    down, or the history did not exist yet): not known."""
    if not os.path.exists(path):
        return None
    db = _ro(path)
    try:
        tick = db.execute("SELECT MAX(t) FROM tick WHERE t <= ?", (int(t_s),)).fetchone()[0]
        if tick is None or t_s - tick > max_age_s:
            return None
        row = db.execute(f"SELECT {COLS} FROM low l JOIN k ON k.id = l.k WHERE k.key = ? AND l.t <= ? "
                         "ORDER BY l.t DESC LIMIT 1", (key, tick)).fetchone()
        return (tick,) + (tuple(row) if row else GONE)
    finally:
        db.close()


if __name__ == "__main__":
    p = os.path.join(tempfile.mkdtemp(), "low_history.db")
    h = open(p)
    a = {"5": ((None, 0), (900.0, 3))}
    assert write(h, 1000, a) == 1 and write(h, 1600, a) == 0
    assert write(h, 2200, {"5": ((1000.0, 1), (900.0, 3))}) == 1 and write(h, 2800, {}) == 1
    assert read(p, "5") == [(1000, None, 0, 900, 3), (2200, 1000, 1, 900, 3), (2800, None, 0, None, 0)]
    assert at(p, "5", 1700) == (1600, None, 0, 900, 3) and at(p, "5", 2900) == (2800,) + GONE and at(p, "5", 9000) is None
    h.close()
    print("ok")
