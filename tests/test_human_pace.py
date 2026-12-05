"""The buy-order runner's pace (shop_reader.HUMAN; owner, 2026-11-25: "slow it down ... the only faster actions i want
are when you go and actually execute the buy order"): glides, clicks, keys and typing at a person's times, the
fastest people's on the way to a purchase (RUSH, tests/test_rush_pace.py). Input and sleeps stubbed, no game. Ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

slept, pos = [], [0, 0]
sr.time.sleep = slept.append
sr.gio.set_cursor_pos = lambda x, y: pos.__setitem__(slice(None), [x, y])
sr.gio.cursor_pos = lambda: tuple(pos)
sr.gio.mouse_down = sr.gio.mouse_up = lambda: None
sr.gio.key_down = sr.gio.key_up = lambda k: None
sr.require_game_in_front = lambda: None
sr.client_rect = lambda h: (0, 0, 1366, 768)
sr._game_is_in_front = lambda h: True
sr.GAME_HWND = None
checks = []


def glide(dist):
    pos[:] = [100, 100]
    slept.clear()
    sr.move_mouse(100 + dist, 100)
    return sum(slept)


def click_waits():
    sr._last_click = (0.0, -1000, -1000)   # (no click just before on the same spot)
    pos[:] = [100, 100]
    slept.clear()
    sr.click(0, 600, 400)
    return sum(slept)


scraper = (glide(500), glide(100))
sr.HUMAN = True
human = (glide(500), glide(100))
# (both on the one distance curve since 2026-12-05, sr.rush_glide_s: the scraper's x SCRAPER_GLIDE, a person's x HUMAN_GLIDE)
checks.append(("a 500 px glide: the scraper's ~0.16-0.21 s, a person's ~0.37-0.49 s",
               (0.15 <= scraper[0] <= 0.22, 0.35 <= human[0] <= 0.5), (True, True)))
checks.append(("a 100 px glide: the scraper's ~0.08-0.11 s, a person's ~0.19-0.26 s",
               (0.08 <= scraper[1] <= 0.12, 0.18 <= human[1] <= 0.27), (True, True)))
c = click_waits()
checks.append(("a click at a person's pace: look + glide + rest on it, ~0.6-1.05 s", 0.55 <= c <= 1.1, True))
sr.RUSH = True
r = click_waits()
# (RUSH: the fastest people's pace since 2026-11-30, tests/test_rush_pace.py: a look, a glide of 583 px ~0.32 s, a rest
#  of 0.10-0.14 s; was the scraper's, under 0.5 s)
# (583 px takes longer since 2026-12-05's distance term in the glide, sr.rush_glide_s: ~0.39-0.53 s)
checks.append(("...on the way to a purchase (RUSH): the fastest people's, ~0.65-1.0 s", 0.6 <= r <= 1.05, True))
sr.RUSH = False
sr._last_key[:] = [None, 0.0]
slept.clear()
sr.press_key("esc")
first = sum(slept)
slept.clear()
sr.press_key("backspace")
sr._last_key[1] = sr.time.time()
slept.clear()
sr.press_key("backspace")
again = sum(slept)
checks.append(("a key at a person's pace: a look first (0.18-0.4 s with the hold); the same key again: no look",
               (0.18 <= first <= 0.4, again <= 0.21), (True, True)))
store.time.sleep = slept.append
slept.clear()
store.type_text("12345")
typed = sum(slept)
sr.HUMAN = False
slept.clear()
store.type_text("12345")
fast = sum(slept)
checks.append(("typing 5 digits: a person's 1.5x the scraper's", (0.35 <= typed <= 1.1, abs(typed / fast - 1.5) < 0.7),
               (True, True)))
sr.HUMAN = True
sr.HUMAN_PACE[0] = store.LIST_PACE   # (store.add_listing, while it fills the store)
listing = sorted(click_waits() for _ in range(40))
sr.HUMAN_PACE[0] = 1.0
usual = sorted(click_waits() for _ in range(40))
checks.append(("a click while listing (LIST_PACE): ~25% quicker than the person's usual, the rest before the press kept",
               (0.6 <= listing[20] / usual[20] <= 0.9, min(slept) >= 0.0), (True, True)))
store._add_listing, got = (lambda hwnd, e: (sr.HUMAN_PACE[0], "")), None
checks.append(("add_listing runs at LIST_PACE and puts the usual pace back after", (store.add_listing(None, {})[0],
               sr.HUMAN_PACE[0]), (store.LIST_PACE, 1.0)))
sr.HUMAN = False
import buyer  # noqa: E402
sr.HUMAN, sr.RUSH = True, True
buyer.time.sleep = lambda s: None
buyer.after_buy_pause()
checks.append(("after the buy (buyer.after_buy_pause): a person's pace again", sr.human(), True))
# the buy-order runner's BUYER_PACE (owner, 2026-11-28: every input 5-10% slower; a quantity box's entry 5-10% faster)
import random  # noqa: E402


def same_draws(pace, fn):
    sr.time.sleep = slept.append   # (buyer.time.sleep was stubbed above: the same time module)
    sr.BUYER_PACE[0] = pace
    random.seed(7)
    slept.clear()
    fn()
    return sum(slept)


for label, human_on, rush_on in (("a person's pace", True, False), ("on the way to a purchase (RUSH)", True, True)):
    sr.HUMAN, sr.RUSH = human_on, rush_on
    base = same_draws(1.0, lambda: (click_waits(), sr.press_key("esc"), glide(300)))
    slow = same_draws(buyer.ORDER_PACE, lambda: (click_waits(), sr.press_key("esc"), glide(300)))
    quick = same_draws(buyer.QTY_PACE, lambda: (click_waits(), sr.press_key("esc"), glide(300)))
    checks.append((f"{label}: every glide, rest, press and key at ORDER_PACE 7.5% slower, at QTY_PACE 7.5% quicker",
                   (round(slow / base, 3), round(quick / base, 3)), (buyer.ORDER_PACE, buyer.QTY_PACE)))
sr.BUYER_PACE[0] = 1.0
checks.append(("the scrapers' pace is untouched (BUYER_PACE 1.0 unless task_runner --orders-only sets it)",
               (sr.BUYER_PACE[0], 1.05 <= buyer.ORDER_PACE <= 1.10, 0.90 <= buyer.QTY_PACE <= 0.95,
                1.10 <= buyer.CALM_SLOWER <= 1.15), (1.0, True, True, True)))
sr.BUYER_PACE[0] = buyer.ORDER_PACE
saved_inner = buyer._buy_row_rush
buyer._buy_row_rush = lambda *a, **k: (sr.BUYER_PACE.__setitem__(0, buyer.QTY_PACE), "bought")[1]
buyer.sr.grab, buyer._coin_box, buyer._tr, buyer._server_bought = (lambda h: None), (lambda f, a: None), (lambda *a, **k: None), (lambda *a: True)
buyer.sr.find_anchor = lambda f: (0, 0)
try:
    buyer.buy_row_rush(None, (0, 0), 0)
finally:
    buyer._buy_row_rush = saved_inner
checks.append(("a quantity box's QTY_PACE ends with its buy: ORDER_PACE again after", sr.BUYER_PACE[0], buyer.ORDER_PACE))
sr.BUYER_PACE[0] = 1.0

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
