"""The store's sale speed against the market's, by kind and N (owner, 2026-12-01: "if we have real sales data per
category or per n or even per cateogry and n pairs, we should see how that compares to the entire market's sales speed
at a category n pair. and assume that we will have similar experience with all our items vs the market in that ratio").

The market's speed is a LISTING's: the middle hours one store's row at our price waits for a buyer, c x N^-b per
kind (market_tts.py: rows found sold or not at their shop's first reading, the shop's age bounded by the room's previous
crawl; run it first, it writes market_time_to_sell.json). r = our store-open hours to sell over the market's hours at
the lot's own N: ONE r per kind, the middle over all our lots of it (owner: "assume that we will have similar experience
with all our items vs the market in that ratio"; by N bucket it is printed as the check, not used: thin buckets hold
6 to 26 lots of ours, all of them lots that sold). Each kind's r is then moved until our real lots, run through the
store replay, take as long on average as they did. In the replay a lot waits r x the market's hours for its kind and N, plus, for a
stack, the time the market really took to buy its further units. Etc: the scrolls' r on Etc's own market hours.
Equipment the same way as the rest (N: identical sales).

    MM_SELL=0.99 EQ_ROWS=rows_all.pkl WIN_DAYS=14 TAIL_DAYS=3 <repo>/.venv-research/bin/python speed_fit.py <repo> <cache dir> <equipment scratch> <lean state.db folder>
"""
import json, math, os
from datetime import datetime, timedelta, timezone
import numpy as np
import flat_cost_all_kinds as FC
import tabs_basic as TB
import trade_items
SS = TB.SS

CST = timezone(timedelta(hours=-6))
ts = lambda s: datetime.fromisoformat(s).replace(tzinfo=CST).timestamp()
SP = np.array(sorted((ts(r["opened_at"]), ts(r["closed_at"])) for r in map(json.loads, open(SS.L + "/store_closed.jsonl")) if r.get("opened_at") and r.get("closed_at")))
SP = SP[SP[:, 1] > SP[:, 0]]
open_s = lambda lo, hi: float(np.clip(np.minimum(SP[:, 1], hi) - np.maximum(SP[:, 0], lo), 0, None).sum())
OPEN = open_s(SP[0, 0], SP[-1, 1]) / (SP[-1, 1] - SP[0, 0])
EP = lambda jd: (np.asarray(jd) - 2440587.5) * 86400
CUM = {k: np.cumsum(u) for k, (_, u) in SS.SALES.items()}
KINDS = ((0, "stackable"), (1, "NX piece"), (2, "Etc"), (3, "equip piece"))      # (our Etc lots are logged as "stackable": told apart by the item)
BUCK = {0: (0, 150, 500, 1000, np.inf), 1: (0, 100, 300, 600, np.inf), 2: (0, 150, 500, 1000, np.inf), 3: (0, 6, 25, np.inf)}
MIN_LOTS, GRACE = 10, 300.0
SPREAD = os.environ.get("SPREAD", "1") == "1"      # a lot's wait is drawn from the estimate's spread (Weibull, the kind's shape) around its middle; 0: every lot waits the same for its N
HELD = {}         # kind index -> our lots not sold in the store (lots(False)), filled by ratios()
MARKET = {}       # kind index -> {c, b, k}: a listing's middle hours to sell = c x N^-b (market_tts.py)
NMIN = {0: 1.0, 1: 1.0, 2: 1.0, 3: 0.5}


def mkt(ki, n):
    """The market's middle hours to sell one unit of kind ki at the rule's N."""
    if not MARKET: MARKET.update({int(k): v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get("TTS_FILE", "market_time_to_sell.json")))).items()})      # (TTS_FILE=sale_time.json: tts_blend.py's estimate of OUR hours, r 1 before the replay match)
    return MARKET[ki]["c"] * max(float(n), NMIN[ki]) ** -MARKET[ki]["b"]


def as_given(ki=0):
    """The curve is our own estimate, to be used as it stands (tts_blend.py, calibrate false): no match to our lots."""
    mkt(ki, 1); return bool(MARKET[ki].get("ours")) and not MARKET[ki].get("calibrate", True)


bucket = lambda ki, n: int(np.searchsorted(BUCK[0 if ki == 2 else ki][1:-1], n, "right"))


def is_open(t):
    """Was our store open at t (epoch seconds; a sale is read up to GRACE seconds after it happened)?"""
    i = np.searchsorted(SP[:, 0], t, "right") - 1
    return (i >= 0) & (t <= SP[np.maximum(i, 0), 1] + GRACE)


def count_n(key, jd):
    """The rule's N of a scroll, NX or Etc item: its sales up to jd, each weighing half as much every 4 days."""
    if key not in SS.SALES: return 0.0
    T = SS.SALES[key][0]; T = T[T <= jd]
    return float((2.0 ** (-(jd - T) / FC.HALF_D)).sum())


def market_hours(key, jd, units):
    """Hours from jd until the market has sold `units` of the item (its real later sales); nan: the record ends first."""
    if key not in SS.SALES: return np.nan
    T, c = SS.SALES[key][0], CUM[key]; i = np.searchsorted(T, jd, "right"); j = np.searchsorted(c, (c[i - 1] if i else 0.0) + units - 1e-9)
    return float((T[j] - jd) * 24) if j < len(T) else np.nan


def eq_group(b):
    """An equipment buy's identical-copies group (cell) in the lean state: the seller's copy at that price; else any
    seller's copy of the item at that price read in the day before; else the item's copy read then whose group fair is
    nearest the fair the buy was made on. None: the item has no group near it."""
    t = b["t"] * 1000
    for q, a in (("SELECT cell FROM e_copy WHERE item = ? AND seller = ? AND abs(price - ?) < 1 AND t <= ? AND cell IS NOT NULL ORDER BY t DESC LIMIT 1", (b["item_id"], b.get("seller"), b["price_each"], t + 600e3)),
                 ("SELECT cell FROM e_copy WHERE item = ? AND abs(price - ?) < 1 AND t BETWEEN ? AND ? AND cell IS NOT NULL ORDER BY t DESC LIMIT 1", (b["item_id"], b["price_each"], t - 86400e3, t + 600e3)),
                 ("SELECT cell FROM e_copy WHERE item = ? AND t BETWEEN ? AND ? AND cell IS NOT NULL AND fair IS NOT NULL ORDER BY abs(fair - ?) LIMIT 1", (b["item_id"], t - 86400e3, t + 600e3, math.log10(max(b.get("fair") or 1, 1))))):
        r = SS.st_.execute(q, a).fetchone()
        if r: return r[0]
    return None


def lots(sold=True):
    """kind index -> rows (units, store-open hours, the rule's N at the buy, the market's units sold while we held it,
    the market's hours to sell as many units from the buy, buy time, item id, the lot's mesos at fair). sold: our lots sold in the store, hours
    from the buy to the last unit sold, over every stretch the store was open in between (a copy listed over several
    nights counts all of them). Not sold: the lots still held or given to the NPC, hours held so far (or to the NPC)."""
    rows = {ki: [] for ki, _ in KINDS}; ki_of = {"stackable": 0, "NX piece": 1, "equip piece": 3}; end = SS.D["t_end"]; e_end = SS.st_.execute("SELECT max(t) FROM e_sale").fetchone()[0] / 1000
    for b in SS.buys:
        if b["kind"] not in ki_of: continue
        npc = [x[3] for x in b["sold"] if x[0] == "NPC"]; done = not b["left"] and not npc and bool(b["sold"])
        if done != sold: continue
        ki = 2 if b["kind"] == "stackable" and trade_items.is_etc(b["item_id"]) else ki_of[b["kind"]]; tb = b["t"]; u = b["units"]; lim = e_end if ki == 3 else EP(end)
        t1 = max(x[3] for x in b["sold"]) if done else (min(npc) if npc else lim)
        if t1 > lim or tb >= lim: continue
        h = max(open_s(tb, t1), 300) / 3600
        if ki == 3:
            cell = eq_group(b)
            if cell is None: continue
            s = np.array([x[0] for x in SS.st_.execute("SELECT t FROM e_sale WHERE item = ? AND cell = ? ORDER BY t", (b["item_id"], cell))], float) / 1000
            n = float((0.5 ** ((tb - s[s < tb]) / (FC.HALF_D * 86400))).sum()); a = s[(s > tb) & (s <= t1 + GRACE)]
            cnt = float(is_open(a).sum()); m = (s[s > tb][0] - tb) / 3600 if (s > tb).any() else np.nan
        else:
            key = str(b["item_id"]); jb, j1 = tb / 86400 + 2440587.5, t1 / 86400 + 2440587.5
            if key not in SS.SALES: continue
            T, U = SS.SALES[key]; i0, i1 = np.searchsorted(T, jb, "right"), np.searchsorted(T, j1 + GRACE / 86400, "right")
            cnt = float(U[i0:i1][is_open(EP(T[i0:i1]))].sum()); m = market_hours(key, jb, u); n = count_n(key, jb)
        rows[ki].append((u, h, n, cnt, m, tb, b["item_id"], u * float(b.get("fair") or b["price_each"])))
    return {ki: np.array(r).reshape(-1, 8) for ki, r in rows.items()}


def real_lots():
    return lots(True)


def by_bucket(R, ki):
    """Our lots' hours over the market's at each lot's N: the middle by N bucket (None: under MIN_LOTS lots), and over
    the whole kind, where a lot not sold in the store counts as longer than any (None: under MIN_LOTS lots in all)."""
    e = BUCK[ki]; x = R[ki]; g = np.searchsorted(e[1:-1], x[:, 2], "right"); q = x[:, 1] / np.array([mkt(ki, n) for n in x[:, 2]])
    held = len(HELD.get(ki, ()))
    return ([float(np.median(q[g == b])) if (g == b).sum() >= MIN_LOTS else None for b in range(len(e) - 1)],
            float(np.median(np.r_[q, np.full(held, np.inf)])) if len(x) >= MIN_LOTS else None)


def raw_ratios(R):
    """kind index -> (N bucket edges, r per bucket): one r for the kind, the middle of its lots' own ratios (a kind
    with under MIN_LOTS lots of ours: the scrolls')."""
    one = {ki: by_bucket(R, ki)[1] for ki, _ in KINDS}
    if MARKET[0].get("ours"): one = {ki: 1.0 for ki, _ in KINDS}      # (the curve is already ours)
    return {ki: (BUCK[ki], [one[ki] if one[ki] is not None else one[0]] * (len(BUCK[ki]) - 1)) for ki, _ in KINDS}


def _match(R, sp):
    """Each kind's r moved until the replay of our real lots takes as long on average as they really did."""
    for _ in range(6):
        r = replay_real(sp, R)
        for ki, _ in KINDS:
            if len(R[ki]) >= MIN_LOTS: sp[ki] = (sp[ki][0], [x * float(R[ki][:, 1].mean() / r["hold"][ki]) for x in sp[ki][1]])
            elif ki == 2: sp[2] = (sp[2][0], list(sp[0][1]))
    return sp


def ratios(R=None):
    """The r per kind the replay runs on. A market curve: our ratio to it, matched to our real lots. An estimate of
    our own hours to be used as it stands (tts_blend.py's, e.g. the 50/50 of ours and the market): the replay's
    mechanics (18 slots, an item's lots one after the other) are matched to our real lots ONCE on our own curve, and
    the estimate then goes through the same mechanics, so a slower estimate shows as slower."""
    R = R or real_lots(); HELD.update(lots(False))
    if not as_given(): return _match(R, raw_ratios(R))
    given = {ki: dict(v) for ki, v in MARKET.items()}; names = {0: "stat scrolls", 1: "NX", 2: "Etc", 3: "equipment"}
    own = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tts_blend_curves.json")))
    for ki in given: MARKET[ki] = dict(given[ki], c=own[names[ki]]["ours"][0], b=own[names[ki]]["ours"][1], calibrate=True)
    sp = _match(R, raw_ratios(R)); MARKET.update(given)
    return sp


def r_of(sp, ki, n):
    return sp[ki][1][bucket(ki, n)]


def hours(sp, ki, n, u, key, jd, u01=0.5):
    """The hours a lot waits, listed, before it sells; nan: never (a stack the market never bought as many of). u01:
    where in the spread of sale times this lot falls (0.5: the middle)."""
    more = market_hours(key, jd, u) - market_hours(key, jd, 1) if u > 1 and ki != 3 else 0.0
    q = (math.log(1 - u01) / math.log(0.5)) ** (1 / MARKET[ki]["k"]) if SPREAD else 1.0
    return r_of(sp, ki, n) * mkt(ki, n) * q + more


def waits(sp):
    """tabs_basic.WAIT: for each lot of C2, the minutes it waits, listed, before it sells."""
    out = []; rng = np.random.RandomState(7)
    for t, ki, key, u, ug, pc, v, ft, nn, *_ in TB.C2:
        h = hours(sp, ki, nn, u, key[2:], SS.W0 + t / 1440, rng.random_sample())
        out.append(h * 60 if h == h else np.inf)
    return out


def replay_real(sp, R=None):
    """Our real lots through the replay (the store always open): mean hours buy to sold by kind."""
    R = R or real_lots(); keep, days, old, trip = TB.C2[:], TB.DAYS, TB.WAIT, TB.TRIP_OPEN; t0 = min(r[:, 5].min() for r in R.values() if len(r)); c2 = []; rng = np.random.RandomState(11)
    for ki, _ in KINDS:
        for j, (u, h, n, cnt, m, tb, iid, _) in enumerate(R[ki]):
            w = hours(sp, ki, n, u, str(int(iid)), tb / 86400 + 2440587.5, rng.random_sample())
            c2.append(((tb - t0) / 60, ki, f"eq{j}" if ki == 3 else f"{ki}{int(iid)}", u, 1.0, 1.0, 1.0, 0.0, n, -1, False, 0, 100 if ki in (0, 2) else 1, 0.0, w * 60 if w == w else np.inf))
    try:
        c2.sort(); TB.C2[:] = [x[:14] for x in c2]; TB.WAIT = [x[14] for x in c2]; TB.TRIP_OPEN = 0.0; TB.DAYS = max(r[:, 5].max() for r in R.values() if len(r)) / 86400 - t0 / 86400
        return TB.sim({k: (0, -1e18) for k in range(4)}, accounts=1)
    finally:
        TB.C2[:] = keep; TB.DAYS = days; TB.WAIT = old; TB.TRIP_OPEN = trip


if __name__ == "__main__":
    R = real_lots(); HELD.update(lots(False)); raw = raw_ratios(R); sp = ratios(R)
    print("our lots sold in the store | still held or given to the NPC: " + "; ".join(f"{k} {len(R[ki])} | {len(HELD[ki])}" for ki, k in KINDS))
    print(f"store open {OPEN:.0%} of the time; our hours are store-open hours; the market's: " + "; ".join(f"{k} {MARKET[ki]['c']:.1f} x N^-{MARKET[ki]['b']:.2f}" for ki, k in ((0, "scrolls"), (1, "NX"), (2, "Etc"), (3, "equipment"))))
    print("kind, N | our lots | our middle, mean hours to sell | the market's middle hours at the lots' middle N | ours / the market's in this group (the middle of each lot's; not used) | the kind's one r | r used in the replay | the wait that gives at that N (hours)")
    for ki, k in KINDS:
        e = sp[ki][0]; g = np.searchsorted(e[1:-1], R[ki][:, 2], "right"); bb = by_bucket(R, ki)[0]
        for b in range(len(e) - 1):
            x = R[ki][g == b]
            if not len(x): continue
            nm = float(np.median(x[:, 2]))
            print(f"  {k:11s} N {e[b]:>4.0f}-{min(e[b + 1], 9999):<4.0f} | {len(x):3d} | {np.median(x[:, 1]):5.2f}, {x[:, 1].mean():5.2f} | {mkt(ki, nm):5.2f} | " + (f"{bb[b]:5.2f}" if bb[b] is not None else "    -") + f" | {raw[ki][1][b]:5.2f} | {sp[ki][1][b]:.2f} | {sp[ki][1][b] * mkt(ki, nm):.2f}")
        if len(R[ki]): print(f"  {k:11s} all         | {len(R[ki]):3d} | {np.median(R[ki][:, 1]):5.2f}, {R[ki][:, 1].mean():5.2f} |")
    r = replay_real(sp, R)
    print("our real lots through the replay at these r: mean hours buy to sold, replay | real: " + "; ".join(f"{k} {r['hold'][ki]:.2f} | {R[ki][:, 1].mean():.2f}" for ki, k in KINDS if len(R[ki])))
