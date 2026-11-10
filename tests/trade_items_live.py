"""Live item trade between two of our characters (owner, 2026-10-16: Brahma, the Mac's character, joins the money
accounts; trade test phase B, the owner watching): the giver hands over the named items (whole stacks, as trade.put_item
always does) through the real checked steps; no mesos ever (the owner: a 5% fee, never). The two PCs coordinate through
the trade window itself, in the swap's order: the receiver requests, the giver accepts and puts its items in, checks
the window and presses TRADE; the receiver waits until the giver's side holds that many items (steady), checks the
window and presses TRADE; both wait for "Trade successful".

Checks (trade.py, as in a swap): the CHARACTER INFO name (receiver) / the notice's name (giver); both names on the
trade window pixel for pixel against the recorded pictures (the Mac's own: *_mac.png); both mesos boxes 0; our side
empty (receiver) / the counts; any doubt: CANCEL, nothing moves.

    python tests/trade_items_live.py receive <me> <partner> <spot_x> <n_items>
    python tests/trade_items_live.py give    <me> <partner> <spot_x> "<item name>" ["<item name>" ...]   (Use or Deco; 9 at most)
e.g. the Mac:  receive Brahma Thrifty 125.5 2
     desk1:    give Thrifty Brahma 130.5 "Earring Evasion Scroll: Greater" "Topwear HP Scroll: Intermediate"
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel
import login
import money_swap as ms
import room_mover as rm
import shop_reader as sr
import store
import trade

role, me, partner, spot_x = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
assert role in ("receive", "give"), "role: receive or give"
log = lambda m: print(m, flush=True)
SETTLE_S, WAIT_ITEMS_S, WAIT_SUCCESS_S = 1.5, 240, 90
GIVE_WAIT_S, READY_WAIT_S, REQUEST_TRIES = 10 * 60, 15 * 60, 4

# The two scripts line up by themselves through the server's notes (owner, 2026-10-16: "the two claudes should
# automatically coordinate instead of relying on me to relay the message"): the giver says READY once it waits for the
# request; the receiver requests only then (a READY from the last READY_WAIT_S counts: either can start first); both
# post the result. Each PC's Claude sees these notes too (pc_share listen).
import pc_share
MACHINES = {"Thrifty": "desk1", "AMWF": "desk2", "Brahma": "mac"}
TAG = "[auto trade test]"


def tell(text):
    try:
        pc_share._post("/api/notes", {"sender": pc_share._cfg()["machine"], "recipient": MACHINES[partner],
                                      "text": f"{TAG} {me} -> {partner}: {text}"})
    except Exception as e:   # noqa: BLE001  (the server out of reach: the other side's timeout decides)
        log(f"(couldn't post the note: {e})")


def ready_seen():
    """True if the partner's PC said READY (to this PC) within the last READY_WAIT_S."""
    from datetime import datetime, timezone
    mine = pc_share._cfg()["machine"]
    try:
        notes = pc_share.all_notes(mine)
    except Exception:   # noqa: BLE001
        return False
    now = datetime.now(timezone.utc)
    for n in notes:
        if n["sender"] == MACHINES[partner] and n["text"].startswith(f"{TAG} {partner} -> {me}: READY"):
            at = datetime.fromisoformat(n["at"].replace("Z", "+00:00"))
            if (now - at).total_seconds() < READY_WAIT_S:
                return True
    return False


sr.FORCE_FRONT[0] += 1   # (the game to the front at once while this runs, even with someone at the PC)

hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)

# to the meeting place (as money_swap.meet, at spot_x)
if not login.ensure_in_game(hwnd, log) or not rm.back_to_entrance(hwnd, log):
    raise SystemExit("not in the game / not at the Entrance")
for _ in range(10):
    if channel.STATE.get("channel") == ms.MEET_CHANNEL or channel.change_channel(hwnd, ms.MEET_CHANNEL, log, confirm=False):
        break
    time.sleep(3)
    rm.to_entrance(hwnd, log)
if channel.STATE.get("channel") != ms.MEET_CHANNEL:
    raise SystemExit(f"couldn't get into channel {ms.MEET_CHANNEL}")
sr.CHANNEL = ms.MEET_CHANNEL
rm.set_location("entrance")
rm.set_minimap(hwnd, "compact")
pos = rm.find_dot(hwnd)
if pos is not None and pos[1] != rm.GROUND_Y:
    rm.change_floor(hwnd, rm.GROUND_Y, log)
rm.walk_to_dot(hwnd, spot_x, lambda m: None)
time.sleep(0.8)
log(f"at channel {ms.MEET_CHANNEL}'s Entrance, minimap {rm.my_dot(sr.grab(hwnd))} (wanted x {spot_x})")


def partner_hint(timeout=180):
    """A point on the partner (above their name tag), from the recorded name-tag picture or, failing that, the name
    tags read by OCR; waits for them to arrive."""
    want = trade._norm(partner)
    end = time.time() + timeout
    while time.time() < end:
        f = sr.grab(hwnd)
        tag = trade.name_tag_at(f, partner)
        if tag is None:
            for (x, y) in store.name_tags(f):
                if trade._close(trade._norm(sr.ocr_text(f[max(0, y - 9):y + 10, max(0, x - 60):x + 61])), want):
                    tag = (x, y)
                    break
        if tag is not None:
            return (tag[0] + trade.TAG_TO_BODY[0], tag[1] + trade.TAG_TO_BODY[1])
        time.sleep(2)
    return None


try:
    if role == "receive":
        n_items = int(sys.argv[5])
        log(f"waiting for {partner}'s READY (up to {READY_WAIT_S // 60} min)")
        end = time.time() + READY_WAIT_S
        while not ready_seen():
            if time.time() > end:
                raise trade.TradeError(f"no READY from {partner}'s PC in {READY_WAIT_S // 60} min")
            time.sleep(3)
        log(f"{partner} is READY: requesting")
        win = None
        for k in range(REQUEST_TRIES):   # (a request not taken in time: asked again)
            hint = partner_hint()
            if hint is None:
                raise trade.TradeError(f"{partner} isn't on screen")
            try:
                win = trade.request_trade(hwnd, partner, me, hint, 60.0, log)   # (checked: names, mesos 0, our side empty)
                break
            except trade.TradeError as e:
                if k == REQUEST_TRIES - 1 or trade.trade_window(sr.grab(hwnd)) is not None:
                    raise
                log(f"  request {k + 1}: {e}: asking again")
                time.sleep(3)
        log(f"trade window open with {partner}; waiting for {n_items} item(s) on their side")
        end, steady, last = time.time() + WAIT_ITEMS_S, 0, -1
        while time.time() < end:
            f = sr.grab(hwnd)
            if trade.trade_window(f) != win:
                raise trade.TradeError("the trade window closed before the items came")
            n = len(trade.filled(f, win, "L"))
            steady = steady + 1 if n == last else 0
            last = n
            if n == n_items and steady >= 4:   # (the same count over ~2 s: the giver has finished putting them in)
                break
            time.sleep(0.5)
        else:
            raise trade.TradeError(f"{last} item(s) on {partner}'s side after {WAIT_ITEMS_S} s, {n_items} expected")
        win, f = trade.verify_window(hwnd, partner, me, my_side_empty=True)
        if len(trade.filled(f, win, "L")) != n_items:
            raise trade.TradeError("the count on their side changed")
        time.sleep(SETTLE_S)
        trade.press_trade(hwnd, partner, me, log)
    else:
        names = sys.argv[5:]
        assert len(names) <= 9, "a trade window holds 9 items: run it again for the rest"
        # (our items' slots first, the inventory open: the Use and Deco tabs read by hovering, as a swap's stock read;
        # a tab is read only if a name is in neither tab read so far: scrolls in Use, NX in Deco)
        tabs = {}
        batch = []
        for want in names:
            hit = None
            for tab in ("use", "deco"):
                if tab not in tabs and hit is None and not any(s["name"] == want for t in tabs.values() for s in t):
                    tabs[tab] = store.read_tab(hwnd, tab)
                hit = hit or next((dict(s, tab=tab) for s in tabs.get(tab, []) if s["name"] == want
                                   and (tab, s["slot"]) not in [(b["tab"], b["slot"]) for b in batch]), None)
            if hit is None:
                raise SystemExit(f"{want!r} isn't in our Use or Deco tab: "
                                 f"{[s['name'] for t in tabs.values() for s in t]}")
            batch.append({"tab": hit["tab"], "slot": hit["slot"], "name": want, "units": hit["count"]})
        log("to give: " + ", ".join(f"{b['name']} x{b['units']} ({b['tab']} slot {b['slot']})" for b in batch))
        store.close_inventory(hwnd)
        tell(f"READY: waiting for {partner}'s trade request ({GIVE_WAIT_S // 60} min) to give "
             + ", ".join(f"{b['name']} x{b['units']}" for b in batch))
        log(f"READY sent to {MACHINES[partner]}: waiting for {partner}'s request")
        win = trade.accept_request(hwnd, partner, me, GIVE_WAIT_S, log)   # (checked: the notice's name, the window's names)
        inv = store.ensure_open(hwnd)
        if inv is None:
            raise trade.TradeError("the inventory won't open")
        if trade.overlaps_window(win, inv):
            raise trade.TradeError("the inventory window is over the trade window")
        for j, it in enumerate(batch):
            if not trade.put_item(hwnd, inv, it["tab"], it["slot"], win, j, log):
                raise trade.TradeError(f"{it['name']} ({it['tab']} slot {it['slot']}) didn't go in")
        win, f = trade.verify_window(hwnd, partner, me, partner_side_empty=True)
        n = len(trade.filled(f, win, "R"))
        if n != len(batch):
            raise trade.TradeError(f"{n} items on our side, {len(batch)} put in")
        time.sleep(SETTLE_S)
        trade.press_trade(hwnd, partner, me, log)
    if trade.wait_success(hwnd, WAIT_SUCCESS_S, log):
        log("TRADE DONE: \"Trade successful\"")
        tell("TRADE DONE (Trade successful)")
    else:
        log("TRADE NOT CONFIRMED: no \"Trade successful\" (check both inventories)")
        try:   # (the screen then: the Mac's "Trade successful" box isn't recognised yet (its picture is Windows'): cut from this)
            import cv2
            p = sr.capture_path("failed", what="trade_not_confirmed")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            cv2.imwrite(p, sr.grab(hwnd))
            log(f"  screen saved: {p}")
        except Exception:   # noqa: BLE001
            pass
        tell("TRADE NOT CONFIRMED: no 'Trade successful' (check both inventories)")
except trade.TradeError as e:
    log(f"TRADE STOPPED: {e}: cancelling, nothing more goes in")
    tell(f"TRADE STOPPED: {e}")
    try:
        trade.cancel(hwnd, log)
    except Exception:   # noqa: BLE001
        pass
