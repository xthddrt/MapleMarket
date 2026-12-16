"""The buy-order runner's time in the game (owner, 2026-11-25: "a buy order runner can't be active in terms of log in
time more than 16 hours in any 24 hour period. so there has to be sufficient log out time and it has to be atleast 8
hours. this does include when you log out while waiting for order counts as log out"): when the account was logged in,
kept in logs/online.json, and how long it may stay in from now. A gap with the account last noted in (a runner
restarted, a long trip) counts as in: the count errs towards less time in the game, never more.
NO LIMIT since 2026-12-15 (LIMIT_S None): the hours are only counted; the shifts alone say who is in (central_server).

    python online.py      the account's hours in the game over the last 24 h, and how long it may stay in
"""
import hashlib
import json
import os
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "logs", "online.json")
DAY_S = 24 * 3600
LIMIT_S = None   # logged in at most this long in any 24 h; None: no limit (owner, 2026-12-15: "turn that off the 19 hour
#                  limit ... it keeps doing what it does"; OWNER_DECISIONS 249). Was 19 h since 2026-12-07 (owner, with the
#                  12 h shifts that put an account in 18 h of some 24: "raise the cap to 19h i dont want to run into an
#                  issue when a swap isn't working because of timing coordinations"), 16 h before
NEED_S = 10 * 60      # an order's login and trip: under this left, no order is served and a runner in the game logs out
BACK_S = 60 * 60      # logged out at the limit holding something to sell: back in for the store with this much ahead


def _key():
    """The account in config.local.json, hashed (its address never on disk here)."""
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f:
            account = json.load(f).get("google_account", "")
    except (OSError, ValueError):
        account = ""
    return hashlib.sha1(account.encode()).hexdigest()[:12]


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def spans(now=None):
    """[[start, end], ...] the account was in the game (epoch seconds); one still open runs to now."""
    now = now or time.time()
    me = _load().get(_key(), {})
    out = [list(s) for s in me.get("spans", [])]
    if me.get("in") and out:
        out[-1][1] = max(out[-1][1], now)
    return out


def note(logged_in, now=None):
    """The account is in the game (or out of it) now: its open span extended, a new one begun, or closed."""
    now = now or time.time()
    data = _load()
    me = data.setdefault(_key(), {"spans": [], "in": False})
    if logged_in and not (me["in"] and me["spans"]):
        me["spans"].append([now, now])
    elif me["in"] and me["spans"]:
        me["spans"][-1][1] = now   # (in since the last note, a gap included; out: counted in until now)
    me["in"] = bool(logged_in)
    me["spans"] = [s for s in me["spans"] if s[1] > now - DAY_S - 3600]
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, PATH)


def _overlap(sp, lo, hi):
    return sum(max(0.0, min(e, hi) - max(s, lo)) for s, e in sp)


def used(now=None, sp=None):
    """Seconds in the game over the 24 h up to now."""
    now = now or time.time()
    sp = spans(now) if sp is None else sp
    return _overlap(sp, now - DAY_S, now)


def available(now=None, sp=None):
    """Seconds the account may stay in the game from now on (a day at most) with no 24 h holding more than LIMIT_S:
    each second in adds one, and the second 24 h before it, if it was in, drops out."""
    if LIMIT_S is None or os.environ.get("MM_NO_LOGIN_LIMIT"):   # (no limit; or, owner, 2026-11-25: a runner they explicitly ask for is forced open)
        return float(DAY_S)
    now = now or time.time()
    sp = spans(now) if sp is None else sp
    u = used(now, sp)
    if u > LIMIT_S:
        return 0.0   # (at it exactly: as much as rolls off may be spent, the loop below)
    step = 60
    for m in range(DAY_S // step):
        lo = now - DAY_S + m * step
        rate = 1.0 - _overlap(sp, lo, lo + step) / step
        if u + rate * step > LIMIT_S:
            return m * step + (LIMIT_S - u) / rate
        u += rate * step
    return float(DAY_S)


def back_at(need=NEED_S, now=None):
    """When, staying out from now, the account may come in again for `need` seconds (epoch seconds)."""
    now = now or time.time()
    sp = [s for s in spans(now)]
    for k in range(0, DAY_S // 900 + 1):   # (every 15 min)
        t = now + k * 900
        if available(t, sp) >= need:
            return t
    return now + DAY_S


def why(now=None):
    now = now or time.time()
    if LIMIT_S is None:
        return f"no login limit: {used(now) / 3600:.1f} h in the game over the last 24 h"
    return (f"the login limit ({LIMIT_S // 3600} h in any 24 h): {used(now) / 3600:.1f} h in the game over the last 24 h, "
            f"{available(now) / 60:.0f} min left")


if __name__ == "__main__":
    t = back_at()
    print(why() + ("" if available() >= NEED_S else f"; in again from {time.strftime('%H:%M', time.localtime(t))}"))
