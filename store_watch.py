"""The money account's store while it's open (store_policy.py): every CHECK_MIN minutes, its unsold rows and the mesos
in its window decide between keeping it open and going back to scraping and buying; then CLOSE STORE, the stock read
item by item and recorded (store.record_inventory; owner, 2026-10-12: "record a hover of all items right after we close
store"), and the session's real profit against the predicted logged (the store's speed k_store learns from it).

    .venv\\Scripts\\python.exe task_runner.py --script store_watch.py      (on its own: watch the store that's open)
"""
import time
from datetime import datetime

import buyer
import shop_reader as sr
import store
import store_policy


def own_store_state():
    """None (no window of our own store), "set up" (our store window up, OPEN STORE not pressed: nothing is for sale) or
    "opened" (store.store_opened); review H2, 2026-10-12. Our store's sign in the room first (packet_shop.own_store_sign;
    owner, 2026-11-26: "everything that can be packeted be done as a primary"), the window on the screen when not known."""
    import packet_shop
    st = packet_shop.own_store_sign()
    if st is not None:
        return None if st == "gone" else st
    hwnd = sr.find_game_window()
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    if a is None or not store.is_own_store(f, a):
        return None
    return "opened" if store.store_opened(f, a) else "set up"


def own_store_open():
    """True if our own store window is on screen (its CLOSE STORE button: a visitor's view of another shop has none)."""
    hwnd = sr.find_game_window()
    f = sr.grab(hwnd)
    a = sr.find_anchor(f)
    return a is not None and store.is_own_store(f, a)


def opened_since(now_if_unknown=True):
    """When the store opened: the last stock record's time when it was taken at the opening (store_open_live.py), else
    now (or None, now_if_unknown False)."""
    import json
    try:
        rec = json.load(open(store.INVENTORY_FILE, encoding="utf-8"))
        if rec["reason"].startswith("store open"):
            return datetime.fromisoformat(rec["taken_at"]).timestamp()
    except (OSError, ValueError, KeyError):
        pass
    return time.time() if now_if_unknown else None


def still_own_store(hwnd, a, looks=4):
    """Our store's window still up: one look that says so, of up to `looks` ~0.5 s apart (2026-10-12 16:02: a single look
    after reading the list missed the CLOSE button, the cursor or a tooltip over it, and the watch stopped with the store
    open). Our store's sign in the room first (packet_shop.own_store_sign), the window when not known."""
    import packet_shop
    st = packet_shop.own_store_sign()
    if st is not None:
        return st != "gone"
    for k in range(looks):
        if k:
            time.sleep(0.5)
        f = sr.grab(hwnd)
        a = sr.find_anchor(f) or a
        if a is not None and store.is_own_store(f, a):
            return True
    return False


OWN_BOX_RIGHT = 80   # our store window's mesos box runs a few pixels further right than a visitor's (191,865 read 19186)


def read_cash(hwnd, a, last_ok, log=print):
    """The mesos in our store window: two looks that agree, and not below the last good reading (a store only adds
    mesos; 07:42 read 19,186 for 187,403); else the last good reading (None if there's none yet)."""
    for _ in range(3):
        one = buyer.read_mesos(sr.grab(hwnd), a, right=OWN_BOX_RIGHT)
        time.sleep(0.3)
        two = buyer.read_mesos(sr.grab(hwnd), a, right=OWN_BOX_RIGHT)
        if one is not None and one == two and (last_ok is None or one >= last_ok):
            return one
        time.sleep(0.5)
    log(f"  (mesos unreadable or below the last good reading {last_ok}: using {last_ok})")
    return last_ok


def watch_until_buying(log=print):
    """True once the store is closed and the stock recorded (time to buy); False if there's no store window or it
    won't close."""
    hwnd = sr.find_game_window()
    if not own_store_open():
        log("store watch: our store's window isn't open")
        return False
    import json
    try:   # (just opened, its list checked by the opening: nothing until CHECK_MIN after it, owner 2026-10-12: "when
        saved = json.load(open(store_policy.OPEN_ROWS, encoding="utf-8"))   # you are done opening the shop ... just do
        wait = saved["opened_at"] + store_policy.CHECK_MIN * 60 - time.time()   # nothing. again re-assess in 1 hour")
    except (OSError, ValueError, KeyError):
        wait = 0
    if wait > 0:
        log(f"store watch: opened {(store_policy.CHECK_MIN * 60 - wait) / 60:.0f} min ago and checked; nothing until "
            f"{time.strftime('%H:%M', time.localtime(time.time() + wait))}")
        time.sleep(wait)
        if not still_own_store(hwnd, None):
            log("store watch: our store's window is gone")
            return False
    try:
        first, _ = store.store_all_rows(hwnd)
    except RuntimeError as e:   # (e.g. a box over the list: 09:23, "Are you sure you want to close your store?")
        log(f"store watch: can't read the store's list ({e})")
        return False
    known = store_policy.open_rows(first)
    if known is None:   # (watching a store whose opening rows weren't saved: its sales count from now)
        opened_ts = opened_since()
        try:   # (the game server's own list, each copy's serial: which copy each sale was; packets off: none)
            import packet_shop
            slots = packet_shop.store_slots((opened_ts or time.time()) - 900)
        except Exception:   # noqa: BLE001
            slots = None
        store_policy.save_open_rows([dict(r, sold=False) for r in first if not r.get("sold")] +
                                    [r for r in first if r.get("sold")], opened_ts, slots=slots)
        try:
            why = store_policy.fill_slots()
        except OSError as e:
            why = repr(e)
        log(f"store watch: each copy's serial {'kept' if why == 'kept' else 'not kept: ' + why} (the Buyers tab's "
            f"sale matching)")
        known = store_policy.open_rows(first)
    opened, opened_ts = known
    cash_ok = None   # (the last good reading: while the store is open its mesos only go up)
    while True:
        try:
            rows, a = store.store_all_rows(hwnd)
        except RuntimeError as e:
            log(f"store watch: can't read the store's list ({e})")
            return False
        if not still_own_store(hwnd, a):
            log("store watch: our store's window is gone")
            return False
        cash = read_cash(hwnd, a, cash_ok, log)
        if cash is not None:
            cash_ok = cash
        feed = buyer.feed()
        meta = buyer._feed["meta"] if feed is not None else None
        d, rec = store_policy.check_store(cash, rows, meta, feed, opened_ts, opened)
        store_policy.log(rec)
        log(f"store watch {time.strftime('%H:%M')}: {rec['sold']} sold, {rec['unsold']} unsold worth {rec['v_store']:,}/h; "
            f"buying would make {rec['v_buy']:,}/h with {cash if cash is not None else '?'} mesos -> {d}")
        if d == "buy":
            if not store.close_store(hwnd):
                log("store watch: the store didn't close")
                return False
            s = store_policy.record_session(rows, meta, feed, opened_ts, opened)
            log(f"store session: {s['units_sold']} units sold in {s['hours']:.2f} h, {s['realized_profit']:,} profit vs "
                f"{s['predicted_profit']:,} predicted")
            inventory = {tab: store.read_tab(hwnd, tab) for tab in store.STOCK_TABS}
            store.close_inventory(hwnd)
            store.record_inventory(inventory, "store closed", feed=feed)
            buyer.set_mesos(cash, "confirmed")   # (read_cash: two looks alike)
            return True
        time.sleep(store_policy.CHECK_MIN * 60)


if __name__ == "__main__":
    watch_until_buying()
